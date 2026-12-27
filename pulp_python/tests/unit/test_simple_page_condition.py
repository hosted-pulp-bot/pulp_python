"""Tests for the simple page conditional request callbacks."""

import hashlib

from django.db import connection
from django.test import RequestFactory, TestCase
from django.test.utils import CaptureQueriesContext

from pulp_python.app.models import PythonDistribution, PythonRepository
from pulp_python.app.pypi.views import _etag_func, _last_modified_func


class TestSimplePageConditionQueries(TestCase):
    """Both condition callbacks share one repository version resolution."""

    @classmethod
    def setUpTestData(cls):
        cls.repo = PythonRepository.objects.create(name="cond-queries")
        cls.distro = PythonDistribution.objects.create(
            name="cond-queries", base_path="cond-queries", repository=cls.repo
        )

    def test_etag_and_last_modified_resolve_the_repo_version_once(self):
        """Calling both callbacks costs the same queries as calling one."""
        request = RequestFactory().get("/pypi/cond-queries/simple/")
        with CaptureQueriesContext(connection) as both:
            etag = _etag_func(request, "cond-queries")
            last_modified = _last_modified_func(request, "cond-queries")

        self.assertIsNotNone(etag)
        self.assertIsNotNone(last_modified)

        single_request = RequestFactory().get("/pypi/cond-queries/simple/")
        with CaptureQueriesContext(connection) as single:
            single_etag = _etag_func(single_request, "cond-queries")

        self.assertEqual(
            len(both.captured_queries),
            len(single.captured_queries),
            "The ETag and Last-Modified callbacks must share one repository version "
            f"resolution: got {len(both.captured_queries)} queries for both callbacks "
            f"against {len(single.captured_queries)} for a single one.",
        )
        self.assertEqual(etag, single_etag)
        repo_ver = self.repo.latest_version()
        raw = f"{repo_ver.number}:{repo_ver.pulp_created.isoformat()}"
        self.assertEqual(etag, hashlib.sha256(raw.encode()).hexdigest()[:16])
        self.assertEqual(last_modified, repo_ver.pulp_created)

    def test_callbacks_return_none_for_unknown_distribution(self):
        """An unresolvable path memoizes None, so both callbacks stay one lookup."""
        request = RequestFactory().get("/pypi/no-such-distro/simple/")
        with CaptureQueriesContext(connection) as both:
            self.assertIsNone(_etag_func(request, "no-such-distro"))
            self.assertIsNone(_last_modified_func(request, "no-such-distro"))

        single_request = RequestFactory().get("/pypi/no-such-distro/simple/")
        with CaptureQueriesContext(connection) as single:
            self.assertIsNone(_etag_func(single_request, "no-such-distro"))

        self.assertEqual(len(both.captured_queries), len(single.captured_queries))
