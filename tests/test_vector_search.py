"""Check distance ranking and recovery for a recently updated local index."""

import unittest
from unittest.mock import Mock

from chromadb.errors import InternalError

from service.vector_search import _distance, query_collection


class VectorSearchTests(unittest.TestCase):
    def test_distance_spaces(self):
        self.assertEqual(_distance([1, 2], [4, 6], "l2"), 25)
        self.assertEqual(_distance([1, 0], [0, 1], "cosine"), 1)
        self.assertEqual(_distance([1, 0], [2, 0], "ip"), -1)
        with self.assertRaises(ValueError):
            _distance([1], [1, 2], "l2")

    def test_recreates_vectors_when_local_segment_is_unavailable(self):
        collection = Mock()
        collection.configuration = {"hnsw": {"space": "l2"}}
        collection.get.side_effect = [
            InternalError("Error finding id"),
            {"ids": ["b", "a"], "documents": ["far", "near"], "metadatas": [{}, {}]},
        ]
        embed = Mock(return_value=[[5.0], [1.0]])
        result = query_collection(collection, [0.0], {"machine_code": "VM-TEST"}, 1, embed)
        self.assertEqual(result["ids"], [["a"]])
        self.assertEqual(result["distances"], [[1.0]])
        embed.assert_called_once_with(["far", "near"])


if __name__ == "__main__":
    unittest.main()
