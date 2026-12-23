from dataclasses import replace
from unittest import TestCase
from unittest.mock import Mock
from uuid import UUID

from backend.france_batch import Application, Outcome, process, run_batch, targets


class FranceBatch(TestCase):
    def setUp(self) -> None:
        self.job = Application(UUID(int=1), UUID(int=2), "EX-1", *([True] * 6))
        self.ledger = Mock()
        self.ledger.claim.return_value = True
        self.adapter = Mock()
        self.adapter.ready.return_value = True
        self.adapter.send.return_value = "EX-1"

    def test_seed(self) -> None:
        rows = targets()
        self.assertEqual(len(rows), 100)
        self.assertEqual(sum(r.wave == 1 for r in rows), 8)
        self.assertEqual(sum(r.segment == "product" for r in rows), 50)

    def test_missing_gate(self) -> None:
        for key in list(vars(self.job))[3:]:
            job = replace(self.job, **{key: False})
            self.assertEqual(process(job, self.ledger, self.adapter), Outcome.BLOCKED)
        self.adapter.ready.assert_not_called()
        self.ledger.claim.assert_not_called()

    def test_timeout_and_restart(self) -> None:
        self.ledger.claim.side_effect = [True, False]
        self.adapter.send.side_effect = TimeoutError
        self.assertEqual(process(self.job, self.ledger, self.adapter), Outcome.UNKNOWN)
        self.assertEqual(process(self.job, self.ledger, self.adapter), Outcome.EXISTING)
        self.adapter.send.assert_called_once()

    def test_wrong_receipt(self) -> None:
        self.adapter.send.return_value = "EX-2"
        self.assertEqual(process(self.job, self.ledger, self.adapter), Outcome.UNKNOWN)

    def test_write_failure(self) -> None:
        self.ledger.finish.side_effect = OSError
        self.assertEqual(process(self.job, self.ledger, self.adapter), Outcome.UNKNOWN)

    def test_continue_after_error(self) -> None:
        broken = Mock()
        broken.ready.side_effect = ValueError
        second = replace(self.job, job_id=UUID(int=3))
        jobs = [(self.job, broken), (second, self.adapter)]
        self.assertEqual(
            list(run_batch(jobs, self.ledger)),
            [(self.job.job_id, Outcome.FAILED), (second.job_id, Outcome.CONFIRMED)],
        )

    def test_real_guard_reopened_with_alias(self) -> None:
        from pathlib import Path
        from tempfile import TemporaryDirectory

        from backend.france_batch import LocalGuard

        with TemporaryDirectory() as folder:
            ledger = LocalGuard(Path(folder))
            self.assertTrue(ledger.claim(self.job))
            alias = replace(self.job, job_id=UUID(int=7))
            reopened = LocalGuard(Path(folder))
            self.assertEqual(process(alias, reopened, self.adapter), Outcome.EXISTING)
            self.adapter.send.assert_not_called()
            other = replace(self.job, company_id=UUID(int=8))
            self.assertEqual(process(other, reopened, self.adapter), Outcome.CONFIRMED)
            self.assertFalse(ledger.claim(other))

    def test_form_rejects_redirect_before_upload(self) -> None:
        from pathlib import Path

        from backend.france_form import FormRoute, SingleForm

        page = Mock(url="https://other.invalid/apply")
        route = FormRoute(
            self.job.company_id,
            self.job.requisition,
            "https://jobs.invalid/apply",
            "https://jobs.invalid/post",
            "#application",
            "Send application",
            "CV",
            "#confirmed",
        )
        form = SingleForm(page, route, {"Name": "Example"}, Path(__file__))
        self.assertEqual(process(self.job, self.ledger, form), Outcome.BLOCKED)
        self.ledger.claim.assert_not_called()
        page.locator.assert_not_called()
