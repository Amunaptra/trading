from __future__ import annotations

import unittest

import app as hub_app


class HubActiveSurfacesTests(unittest.TestCase):
    def setUp(self) -> None:
        self.app = hub_app.create_app()
        self.client = self.app.test_client()

    def test_retired_lab_links_are_not_rendered(self) -> None:
        response = self.client.get("/")
        body = response.get_data(as_text=True)

        self.assertEqual(response.status_code, 200)
        self.assertNotIn("LLM Lab", body)
        self.assertNotIn("Grid Lab", body)
        self.assertNotIn(":8097", body)
        self.assertNotIn(":8750", body)

    def test_retired_lab_services_and_upstreams_are_not_registered(self) -> None:
        self.assertNotIn("llm-lab-cycle", hub_app.CRITICAL_SERVICES)
        self.assertNotIn("llm-lab-ui", hub_app.CRITICAL_SERVICES)
        self.assertNotIn("grid-lab-candidates", hub_app.CRITICAL_SERVICES)
        self.assertNotIn("grid-lab-ui", hub_app.CRITICAL_SERVICES)
        self.assertNotIn("llm", hub_app.UPSTREAMS)
        self.assertNotIn("grid", hub_app.UPSTREAMS)
        self.assertNotIn("execution-v4-signal-ready", hub_app.PIPELINES)
        self.assertNotIn("execution-v4-signal-ready", hub_app.CRITICAL_SERVICES)
        self.assertIn("execution-v4-strategy-ready", hub_app.PIPELINES)
        self.assertIn("execution-v4-strategy-ready", hub_app.CRITICAL_SERVICES)

        with self.app.test_request_context("/"):
            links = hub_app._public_links()
        self.assertNotIn("llm_ui", links)
        self.assertNotIn("grid_ui", links)


if __name__ == "__main__":
    unittest.main()
