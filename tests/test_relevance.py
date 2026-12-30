import unittest

from src.relevance import is_relevant, topic_alias, topic_terms

# (topic, title, url, snippet, expected)
CASES = [
    ("Array traversal techniques", "Tree Traversal Techniques - GeeksforGeeks",
     "https://www.geeksforgeeks.org/dsa/tree-traversals-inorder-preorder-and-postorder", "", False),
    ("Array traversal techniques", "Coding Interview Tree Traversal Crash Course",
     "https://www.freecodecamp.org/news/coding-interview-tree-traversal-crash-course", "", False),
    ("Array traversal techniques", "Traversal in Array - GeeksforGeeks",
     "https://www.geeksforgeeks.org/dsa/traversal-in-array", "", True),
    ("Array traversal techniques", "C Program to Traverse an Array",
     "https://www.geeksforgeeks.org/c/c-program-to-traverse-an-array", "", True),
    ("Array traversal techniques", "Look at the docs", "https://x.com/at-a-glance", "", False),
    ("artificial intelligence", "The 2026 IBM Guide to AI", "https://www.ibm.com/think/topics/ai-guide", "", True),
    ("artificial intelligence", "Oxbridge AI Class", "https://x.com/a", "said the main thing", True),
    ("artificial intelligence", "Said the main thing", "https://x.com/b", "", False),
    ("machine learning", "What is ML? - IBM", "https://www.ibm.com/think/topics/ml", "", True),
    ("Asymptotic complexity analysis", "Asymptotic Analysis - GeeksforGeeks", "https://g.org/asymptotic-notation", "", True),
    ("Asymptotic complexity analysis", "Life at Akuna", "https://akunacapital.com/life", "", False),
    ("sorting techniques", "Sorting Algorithms", "https://g.org/sorting", "", True),
    ("C++ templates", "Templates in C++", "https://g.org/cpp-templates", "", True),
    ("Sliding window foundations", "Windows Presentation Foundation", "https://x.com/wpf", "", False),
]


class RelevanceTest(unittest.TestCase):
    def test_cases(self):
        for topic, title, url, body, want in CASES:
            with self.subTest(topic=topic, title=title):
                got = is_relevant(topic_terms(topic), title, url, body, alias=topic_alias(topic))
                self.assertEqual(got, want)


if __name__ == "__main__":
    unittest.main()
