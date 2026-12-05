"""Unit tests for ContextSlicer and PromptAssembler."""

import unittest
from orchestra.context.indexer import DocumentSection
from orchestra.context.retrieval import RetrievalResult
from orchestra.context.slicer import ContextSlicer
from orchestra.context.prompt import PromptAssembler


class TestContextSlicer(unittest.TestCase):
    def test_slicing_with_provenance_and_budget(self):
        sec1 = DocumentSection(
            doc_path="docs/auth.md",
            section_id="auth#jwt",
            heading="JWT Validation",
            level=2,
            content="JWT tokens must be RS256 with 15min expiry.",
            token_count=12,
            content_hash="abc12345",
            tags=["auth"],
            entities=["JWT"],
        )
        sec2 = DocumentSection(
            doc_path="docs/auth.md",
            section_id="auth#pwd",
            heading="Password Policy",
            level=2,
            content="Passwords must be at least 12 characters.",
            token_count=10,
            content_hash="def67890",
            tags=["auth"],
            entities=["Password"],
        )

        results = [
            RetrievalResult(section=sec1, score=0.95, reason="Exact match JWT"),
            RetrievalResult(section=sec2, score=0.50, reason="Partial match auth"),
        ]

        slicer = ContextSlicer(max_tokens=20)
        sliced_items = slicer.slice_and_format(results)

        # Budget of 20 tokens should include sec1 (12 tokens) and drop or compress sec2
        self.assertEqual(len(sliced_items), 1)
        item = sliced_items[0]
        self.assertIn("docs/auth.md#JWT Validation", item.header)
        self.assertIn("RS256", item.content)
        self.assertEqual(item.content_hash, "abc12345")


class TestPromptAssembler(unittest.TestCase):
    def test_static_prefix_and_dynamic_suffix_separation(self):
        assembler = PromptAssembler()
        prompt = assembler.assemble(
            static_kernel="# AGENTS.md Kernel\nBe terse.",
            role_instructions="You are backend engineer.",
            domain_policies="Never touch production database.",
            task_objective="Implement auth refresh",
            target_files=["auth/refresh.py"],
            context_slices=["<!-- Sourced from docs/auth.md -->\nRS256 keys"],
            criteria=["Endpoint returns 200 on valid token"],
        )

        self.assertTrue(prompt.static_prefix)
        self.assertTrue(prompt.dynamic_suffix)
        self.assertIn("AGENTS.md Kernel", prompt.static_prefix)
        self.assertIn("backend engineer", prompt.static_prefix)
        self.assertIn("Implement auth refresh", prompt.dynamic_suffix)
        self.assertIn("auth/refresh.py", prompt.dynamic_suffix)

        # Verify hash stability
        self.assertTrue(prompt.prefix_hash)
        self.assertTrue(prompt.suffix_hash)
        self.assertEqual(len(prompt.prefix_hash), 16)


if __name__ == "__main__":
    unittest.main()
