import unittest

from src.services.domain_service import belongs_to, clean_url, host_of, root_domain


class DomainHelpersTest(unittest.TestCase):
    def test_host_and_root(self):
        self.assertEqual(host_of("https://www.ibm.com/think"), "ibm.com")
        self.assertEqual(root_domain("docs.aws.amazon.com"), "amazon.com")
        self.assertEqual(root_domain("www.bbc.co.uk"), "bbc.co.uk")

    def test_belongs_to(self):
        self.assertTrue(belongs_to("https://developer.ibm.com/x", "ibm.com"))
        self.assertFalse(belongs_to("https://notibm.com/x", "ibm.com"))

    def test_clean_url(self):
        self.assertEqual(clean_url("https://a.com/b/#frag"), "https://a.com/b")


if __name__ == "__main__":
    unittest.main()
