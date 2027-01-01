import unittest
from unittest.mock import patch

from fastapi.testclient import TestClient

from src.app import app
from src.dto import PageResearchLink, PageResearchResponse
from src.exceptions import DomainNotFoundError

client = TestClient(app)

FAKE = PageResearchResponse(
    company="IBM", domain="ibm.com", topic="ai",
    official=[PageResearchLink(title="What is AI", url="https://www.ibm.com/think/topics/ai", site="ibm.com", hits=3)],
    trusted=[],
)


PATCH = "src.controller.page_research_controller.page_research_service.page_research"


class PageResearchEndpointTest(unittest.TestCase):
    def test_health(self):
        r = client.get("/api/health")
        self.assertEqual(r.status_code, 200)
        self.assertEqual(r.json(), {"status": "ok"})

    def test_post_json_body(self):
        with patch(PATCH, return_value=FAKE) as m:
            r = client.post("/api/page-research", json={"company": "IBM", "topic": "ai"})
        self.assertEqual(r.status_code, 200)
        self.assertEqual(r.json()["official"][0]["url"], "https://www.ibm.com/think/topics/ai")
        req = m.call_args.args[0]
        self.assertEqual((req.company, req.topic, req.limit, req.fallback), ("IBM", "ai", 10, True))

    def test_optional_fields(self):
        with patch(PATCH, return_value=FAKE) as m:
            client.post("/api/page-research",
                        json={"company": "IBM", "topic": "ai", "limit": 5, "fallback": False})
        req = m.call_args.args[0]
        self.assertEqual((req.limit, req.fallback), (5, False))

    def test_missing_topic_is_422(self):
        self.assertEqual(client.post("/api/page-research", json={"company": "IBM"}).status_code, 422)

    def test_limit_out_of_range_is_422(self):
        r = client.post("/api/page-research", json={"company": "IBM", "topic": "ai", "limit": 500})
        self.assertEqual(r.status_code, 422)

    def test_get_not_allowed(self):
        self.assertEqual(client.get("/api/page-research").status_code, 405)

    def test_unknown_company_is_404(self):
        with patch(PATCH, side_effect=DomainNotFoundError("Nope")):
            r = client.post("/api/page-research", json={"company": "Nope", "topic": "ai"})
        self.assertEqual(r.status_code, 404)
        self.assertIn("Nope", r.json()["detail"])


if __name__ == "__main__":
    unittest.main()
