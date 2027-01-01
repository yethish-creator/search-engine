import unittest
from unittest.mock import patch

from fastapi.testclient import TestClient

from src.app import app
from src.dto import (BatchLink, BatchPageResearchRequest, BatchPageResearchResponse,
                     PageResearchLink, PageResearchResponse)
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


class BatchEndpointTest(unittest.TestCase):
    BATCH_PATCH = "src.controller.page_research_controller.page_research_service.page_research_batch"

    def test_batch_shape_and_service_call(self):
        fake = BatchPageResearchResponse(
            company="IBM", domain="ibm.com",
            results={"ai": [BatchLink(title="t", url="https://ibm.com/a", site="ibm.com", hits=1,
                                      source="official")],
                     "ml": []})
        with patch(self.BATCH_PATCH, return_value=fake) as m:
            r = client.post("/api/page-research/batch",
                            json={"company": "IBM", "topics": ["ai", "ml"]})
        self.assertEqual(r.status_code, 200)
        body = r.json()
        self.assertEqual(list(body["results"]), ["ai", "ml"])
        self.assertEqual(body["results"]["ai"][0]["source"], "official")
        req = m.call_args.args[0]
        self.assertEqual((req.topics, req.limit, req.fallback), (["ai", "ml"], 10, True))

    def test_empty_topics_is_422(self):
        r = client.post("/api/page-research/batch", json={"company": "IBM", "topics": []})
        self.assertEqual(r.status_code, 422)

    def test_too_many_topics_is_422(self):
        r = client.post("/api/page-research/batch",
                        json={"company": "IBM", "topics": [f"t{i}" for i in range(11)]})
        self.assertEqual(r.status_code, 422)

    def test_unknown_company_is_404(self):
        with patch(self.BATCH_PATCH, side_effect=DomainNotFoundError("Nope")):
            r = client.post("/api/page-research/batch", json={"company": "Nope", "topics": ["ai"]})
        self.assertEqual(r.status_code, 404)


class BatchServiceTest(unittest.TestCase):
    def _fake_single(self, req):
        link = PageResearchLink(title=req.topic, url=f"https://ibm.com/{req.topic}", site="ibm.com", hits=1)
        return PageResearchResponse(company=req.company, domain=req.domain, topic=req.topic,
                                    official=[link] if req.topic != "empty" else [],
                                    trusted=[link.model_copy(update={"url": "https://g.org/x"})]
                                    if req.topic == "empty" else [])

    def test_groups_by_topic_dedupes_and_tags_source(self):
        from src.services import page_research_service as svc
        req = BatchPageResearchRequest(company=" IBM ", domain="ibm.com",
                                       topics=["ai", "AI ", "  empty\n", "ml"])
        with patch.object(svc, "page_research", side_effect=self._fake_single) as m:
            res = svc.page_research_batch(req)
        self.assertEqual(list(res.results), ["ai", "empty", "ml"])   # duplicate "AI " dropped, order kept
        self.assertEqual(m.call_count, 3)
        self.assertEqual(res.results["ai"][0].source, "official")
        self.assertEqual(res.results["empty"][0].source, "trusted")
        self.assertEqual(res.company, "IBM")

    def test_unknown_company_raises(self):
        from src.services import page_research_service as svc
        with patch.object(svc, "cached_domain", return_value=None):
            with self.assertRaises(DomainNotFoundError):
                svc.page_research_batch(BatchPageResearchRequest(company="Nope", topics=["ai"]))


if __name__ == "__main__":
    unittest.main()
