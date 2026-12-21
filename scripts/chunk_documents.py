"""Split machine SOP Markdown into heading-aware chunks using Nomic's tokenizer.

The Nomic WordPiece vocabulary is read from the already-installed Ollama GGUF
model. No tokenizer or embedding model is downloaded by this script.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import math
import os
import re
import struct
import sys
from collections.abc import Mapping
from dataclasses import dataclass
from pathlib import Path
from typing import Any, BinaryIO

import yaml
from dotenv import load_dotenv
from tokenizers import Tokenizer, models, normalizers, pre_tokenizers

PROJECT_ROOT = Path(__file__).resolve().parents[1]
FRONTMATTER_RE = re.compile(
    r"\A(?:\ufeff)?---[ \t]*\r?\n(.*?)\r?\n---[ \t]*(?:\r?\n|\Z)",
    re.DOTALL,
)
HEADING_RE = re.compile(r"(?m)^##[ \t]+(.+?)[ \t]*\r?\n")
DEFAULT_CHUNK_TOKENS = 400
DEFAULT_OVERLAP_TOKENS = 50
MIN_CHUNK_TOKENS = 300
MAX_CHUNK_TOKENS = 450
GGUF_PRIMITIVE_SIZES = {0: 1, 1: 1, 2: 2, 3: 2, 4: 4, 5: 4, 6: 4, 7: 1, 10: 8, 11: 8, 12: 8}


@dataclass(frozen=True)
class SOPChunk:
    id: str
    text: str
    metadata: dict[str, str | int]


def resolve_project_path(value: str | Path) -> Path:
    path = Path(value).expanduser()
    return path.resolve() if path.is_absolute() else (PROJECT_ROOT / path).resolve()


def load_settings() -> dict[str, str]:
    load_dotenv(PROJECT_ROOT / ".env")
    return {
        "kb_dir": os.getenv("KB_DIR", "./knowledge_base"),
        "chroma_dir": os.getenv("CHROMA_DIR", "../jss-pharma-rag-demo/chroma_db"),
        "ollama_base_url": os.getenv("OLLAMA_BASE_URL", "http://127.0.0.1:11434").rstrip("/"),
        "embed_model": os.getenv("EMBED_MODEL", "nomic-embed-text"),
    }


def _read_gguf_string(stream: BinaryIO) -> str:
    raw_length = stream.read(8)
    if len(raw_length) != 8:
        raise ValueError("Unexpected end of GGUF metadata while reading a string length.")
    (length,) = struct.unpack("<Q", raw_length)
    if length > 100_000_000:
        raise ValueError(f"GGUF string length is implausibly large: {length}.")
    raw = stream.read(length)
    if len(raw) != length:
        raise ValueError("Unexpected end of GGUF metadata while reading a string.")
    return raw.decode("utf-8")


def _skip_gguf_value(stream: BinaryIO, value_type: int) -> None:
    if value_type == 8:
        _read_gguf_string(stream)
        return
    if value_type == 9:
        raw = stream.read(12)
        if len(raw) != 12:
            raise ValueError("Unexpected end of GGUF metadata while reading an array header.")
        element_type, count = struct.unpack("<IQ", raw)
        if count > 100_000_000:
            raise ValueError(f"GGUF array length is implausibly large: {count}.")
        if element_type == 8:
            for _ in range(count):
                _read_gguf_string(stream)
            return
        size = GGUF_PRIMITIVE_SIZES.get(element_type)
        if size is None:
            raise ValueError(f"Unsupported GGUF array element type: {element_type}.")
        stream.seek(count * size, os.SEEK_CUR)
        return
    size = GGUF_PRIMITIVE_SIZES.get(value_type)
    if size is None:
        raise ValueError(f"Unsupported GGUF metadata value type: {value_type}.")
    stream.seek(size, os.SEEK_CUR)


def _tokenizer_from_gguf(path: Path) -> Tokenizer:
    with path.open("rb") as stream:
        header = stream.read(24)
        if len(header) != 24 or header[:4] != b"GGUF":
            raise ValueError(f"Installed embedding model is not a supported GGUF file: {path}")
        version, _tensor_count, metadata_count = struct.unpack("<IQQ", header[4:])
        if version not in (2, 3):
            raise ValueError(f"Unsupported GGUF version {version} in {path}.")

        architecture: str | None = None
        tokenizer_model: str | None = None
        vocabulary: list[str] | None = None
        for _ in range(metadata_count):
            key = _read_gguf_string(stream)
            raw_type = stream.read(4)
            if len(raw_type) != 4:
                raise ValueError("Unexpected end of GGUF metadata while reading a value type.")
            (value_type,) = struct.unpack("<I", raw_type)

            if key in ("general.architecture", "tokenizer.ggml.model") and value_type == 8:
                value = _read_gguf_string(stream)
                if key == "general.architecture":
                    architecture = value
                else:
                    tokenizer_model = value
                continue

            if key == "tokenizer.ggml.tokens" and value_type == 9:
                raw_array = stream.read(12)
                if len(raw_array) != 12:
                    raise ValueError("Unexpected end of GGUF metadata while reading the tokenizer vocabulary.")
                element_type, count = struct.unpack("<IQ", raw_array)
                if element_type != 8 or count > 1_000_000:
                    raise ValueError("The installed Nomic GGUF has an unsupported tokenizer vocabulary format.")
                vocabulary = [_read_gguf_string(stream) for _ in range(count)]
                continue

            _skip_gguf_value(stream, value_type)

    if not architecture or not architecture.startswith("nomic"):
        raise ValueError(f"Expected a Nomic GGUF, found architecture {architecture!r} in {path}.")
    if tokenizer_model != "bert" or not vocabulary:
        raise ValueError(
            f"Expected the Nomic BERT tokenizer vocabulary in {path}; model={tokenizer_model!r}."
        )
    vocab = {token: index for index, token in enumerate(vocabulary)}
    if "[UNK]" not in vocab:
        raise ValueError("The installed Nomic vocabulary has no [UNK] token.")

    tokenizer = Tokenizer(
        models.WordPiece(
            vocab=vocab,
            unk_token="[UNK]",
            continuing_subword_prefix="##",
            max_input_chars_per_word=100,
        )
    )
    tokenizer.normalizer = normalizers.BertNormalizer(
        clean_text=True,
        handle_chinese_chars=True,
        strip_accents=None,
        lowercase=True,
    )
    tokenizer.pre_tokenizer = pre_tokenizers.BertPreTokenizer()
    return tokenizer


def _ollama_model_blob(model_name: str) -> Path:
    """Resolve a locally installed Ollama model manifest to its GGUF blob."""
    tag = model_name.split(":", 1)[1] if ":" in model_name else "latest"
    model = model_name.split(":", 1)[0]
    models_root = Path(os.getenv("OLLAMA_MODELS", Path.home() / ".ollama" / "models")).expanduser()
    manifest_candidates = [
        models_root / "manifests" / "registry.ollama.ai" / "library" / model / tag,
        models_root / "manifests-v2" / "registry.ollama.ai" / "library" / model / tag,
    ]
    for manifest_path in manifest_candidates:
        if not manifest_path.is_file():
            continue
        try:
            manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
            model_layer = next(
                layer
                for layer in manifest.get("layers", [])
                if layer.get("mediaType") == "application/vnd.ollama.image.model"
            )
            digest = str(model_layer["digest"]).removeprefix("sha256:")
            blob = models_root / "blobs" / f"sha256-{digest}"
            if blob.is_file():
                return blob
        except (OSError, KeyError, StopIteration, json.JSONDecodeError) as exc:
            raise ValueError(f"Could not resolve local Ollama manifest {manifest_path}: {exc}") from exc
    raise FileNotFoundError(
        f"Could not find the local Ollama GGUF for {model_name!r} under {models_root}. "
        "Install this embedding model in Ollama first, then rerun; this script will not download it."
    )


def load_nomic_tokenizer(model_name: str | None = None) -> Tokenizer:
    saved = os.getenv("NOMIC_TOKENIZER_PATH")
    if saved:
        return Tokenizer.from_file(str(resolve_project_path(saved)))
    settings = load_settings()
    name = model_name or settings["embed_model"]
    return _tokenizer_from_gguf(_ollama_model_blob(name))


def _read_sop(
    path: Path, kb_root: Path
) -> tuple[str, str, list[str], str, str, list[tuple[str, str]]]:
    raw = path.read_bytes()
    text = raw.decode("utf-8-sig")
    match = FRONTMATTER_RE.match(text)
    if not match:
        raise ValueError(f"Missing YAML front matter in {path}.")
    metadata: Any = yaml.safe_load(match.group(1))
    if not isinstance(metadata, Mapping):
        raise ValueError(f"YAML front matter must be a mapping in {path}.")

    machine_code = metadata.get("machine_code")
    scope = metadata.get("scope")
    aliases = metadata.get("aliases")
    if not isinstance(machine_code, str) or not machine_code.strip():
        raise ValueError(f"Missing or invalid machine_code in {path}.")
    if not isinstance(scope, str) or not scope.strip():
        raise ValueError(f"Missing or invalid scope in {path}.")
    if not isinstance(aliases, list) or any(not isinstance(item, str) or not item.strip() for item in aliases):
        raise ValueError(f"Missing or invalid aliases list in {path}.")

    body = text[match.end() :].strip()
    title_match = re.search(r"(?m)^#[ \t]+(.+?)[ \t]*$", body)
    title = title_match.group(1).strip() if title_match else path.stem
    heading_matches = list(HEADING_RE.finditer(body))
    if not heading_matches:
        raise ValueError(f"No ## sections found in {path}.")

    sections: list[tuple[str, str]] = []
    for index, heading_match in enumerate(heading_matches):
        start = heading_match.end()
        end = heading_matches[index + 1].start() if index + 1 < len(heading_matches) else len(body)
        section_body = body[start:end].strip()
        heading = heading_match.group(1).strip()
        sections.append((heading, section_body))

    relative = path.resolve().relative_to(kb_root.resolve()).as_posix()
    return machine_code.strip(), scope.strip(), [item.strip() for item in aliases], relative, title, sections


def discover_sops(kb_dir: Path) -> list[Path]:
    machine_dir = kb_dir / "machines"
    paths = sorted(path for path in machine_dir.rglob("*.md") if path.is_file())
    if not paths:
        raise FileNotFoundError(f"No Markdown machine SOPs found in {machine_dir}.")
    return paths


def _token_ranges(total: int, chunk_size: int, overlap: int) -> list[tuple[int, int]]:
    if total <= MAX_CHUNK_TOKENS:
        return [(0, total)] if total else []

    # Balance windows across a long section so the final chunk is not a tiny tail.
    count = math.ceil((total - overlap) / (MAX_CHUNK_TOKENS - overlap))
    total_window_tokens = total + overlap * (count - 1)
    base, extra = divmod(total_window_tokens, count)
    sizes = [base + (1 if index < extra else 0) for index in range(count)]
    if min(sizes) < MIN_CHUNK_TOKENS or max(sizes) > MAX_CHUNK_TOKENS:
        # For an unavoidable 451-549-token section, retain an exact 50-token
        # overlap and a short final chunk rather than crossing a ## boundary.
        starts = list(range(0, total, chunk_size - overlap))
        return [(start, min(start + chunk_size, total)) for start in starts]

    ranges: list[tuple[int, int]] = []
    start = 0
    for size in sizes:
        end = min(start + size, total)
        ranges.append((start, end))
        start = end - overlap
    return ranges


def _slice_by_offsets(text: str, offsets: list[tuple[int, int]], start: int, end: int) -> str:
    char_start = 0 if start == 0 else offsets[start][0]
    char_end = len(text) if end == len(offsets) else offsets[end][0]
    return text[char_start:char_end].strip()


def chunk_sop_sections(
    machine_code: str, scope: str, aliases: list[str], source_filename: str,
    title: str, sections: list[tuple[str, str]], source_digest: str, tokenizer: Tokenizer,
    chunk_size: int = DEFAULT_CHUNK_TOKENS, overlap: int = DEFAULT_OVERLAP_TOKENS,
) -> list[SOPChunk]:
    if not MIN_CHUNK_TOKENS <= chunk_size <= MAX_CHUNK_TOKENS or overlap != DEFAULT_OVERLAP_TOKENS:
        raise ValueError("Use a chunk size of 300–450 and an overlap of 50 tokens.")
    chunks = []
    for heading, body in sections:
        section_text = f"# {title}\n\n## {heading}\n\n{body}".strip()
        encoding = tokenizer.encode(section_text, add_special_tokens=False)
        for index, (start, end) in enumerate(_token_ranges(len(encoding.ids), chunk_size, overlap)):
            identity = "\0".join((source_filename, machine_code, heading, str(index)))
            chunk_id = "sopchunk:" + hashlib.sha256(identity.encode("utf-8")).hexdigest()[:32]
            metadata: dict[str, str | int] = {
                "record_type": "sop_chunk",
                "machine_code": machine_code,
                "scope": scope,
                "aliases": json.dumps(aliases, ensure_ascii=False),
                "source_filename": source_filename,
                "section_heading": heading,
                "section_headings": json.dumps([heading], ensure_ascii=False),
                "chunk_id": chunk_id,
                "chunk_index": index,
                "token_count": end - start,
                "source_sha256": source_digest,
            }
            chunks.append(SOPChunk(
                chunk_id, _slice_by_offsets(section_text, encoding.offsets, start, end), metadata
            ))
    return chunks


def create_chunks(
    kb_dir: Path | None = None,
    tokenizer: Tokenizer | None = None,
    chunk_size: int = DEFAULT_CHUNK_TOKENS,
    overlap: int = DEFAULT_OVERLAP_TOKENS,
) -> list[SOPChunk]:
    if not MIN_CHUNK_TOKENS <= chunk_size <= MAX_CHUNK_TOKENS:
        raise ValueError(f"chunk_size must be from {MIN_CHUNK_TOKENS} to {MAX_CHUNK_TOKENS}.")
    if overlap != DEFAULT_OVERLAP_TOKENS:
        raise ValueError(f"overlap is fixed at {DEFAULT_OVERLAP_TOKENS} tokens for this index.")

    settings = load_settings()
    kb_root = kb_dir or resolve_project_path(settings["kb_dir"])
    tokenizer = tokenizer or load_nomic_tokenizer(settings["embed_model"])
    chunks: list[SOPChunk] = []
    for path in discover_sops(kb_root):
        machine_code, scope, aliases, source_filename, title, sections = _read_sop(path, kb_root)
        source_digest = hashlib.sha256(path.read_bytes()).hexdigest()
        chunks.extend(chunk_sop_sections(
            machine_code, scope, aliases, source_filename, title, sections,
            source_digest, tokenizer, chunk_size, overlap,
        ))
    return chunks


def write_jsonl(chunks: list[SOPChunk], destination: Path) -> None:
    destination.parent.mkdir(parents=True, exist_ok=True)
    with destination.open("w", encoding="utf-8", newline="\n") as output:
        for chunk in chunks:
            output.write(
                json.dumps(
                    {"id": chunk.id, "text": chunk.text, "metadata": chunk.metadata},
                    ensure_ascii=False,
                )
                + "\n"
            )


def main() -> int:
    parser = argparse.ArgumentParser(description="Chunk all machine SOP Markdown by ## heading.")
    parser.add_argument("--output", type=Path, default=PROJECT_ROOT / "data" / "chunks.jsonl")
    parser.add_argument("--chunk-tokens", type=int, default=DEFAULT_CHUNK_TOKENS)
    parser.add_argument("--overlap", type=int, default=DEFAULT_OVERLAP_TOKENS)
    parser.add_argument("--kb-dir", type=Path, default=None)
    parser.add_argument("--export-tokenizer", type=Path, help="Save the local Nomic tokenizer for container use.")
    args = parser.parse_args()

    try:
        if args.export_tokenizer:
            destination = resolve_project_path(args.export_tokenizer)
            destination.parent.mkdir(parents=True, exist_ok=True)
            load_nomic_tokenizer().save(str(destination))
            print(f"Saved local Nomic tokenizer to {destination}")
            return 0
        chunks = create_chunks(args.kb_dir, chunk_size=args.chunk_tokens, overlap=args.overlap)
        write_jsonl(chunks, args.output)
    except (OSError, UnicodeDecodeError, ValueError, yaml.YAMLError) as exc:
        print(f"Chunking failed: {exc}", file=sys.stderr)
        return 1

    short_sections = sum(int(chunk.metadata["token_count"]) < MIN_CHUNK_TOKENS for chunk in chunks)
    print(f"SOP chunks: {len(chunks)}")
    print(
        f"Chunk target: {args.chunk_tokens}; hard maximum: {MAX_CHUNK_TOKENS}; "
        f"overlap: {args.overlap}"
    )
    if short_sections:
        print(
            f"Short heading-bounded chunks: {short_sections} (source sections under {MIN_CHUNK_TOKENS} tokens "
            "or unavoidable final tails; headings are not merged)."
        )
    print(f"Wrote: {args.output.resolve()}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
