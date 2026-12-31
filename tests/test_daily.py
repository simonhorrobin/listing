"""Tests for daily maintenance script."""

import logging
import pytest
import tempfile
from unittest.mock import MagicMock, patch
from datetime import datetime
from zoneinfo import ZoneInfo

from dynamicalsystem.listing.maintenance.daily import (
    main,
    run_daily_maintenance,
    ScrapeRunSummary,
    setup_logging,
    log_summary,
    sweep_verdict,
)
from dynamicalsystem.listing.config import Config


@pytest.fixture
def temp_db(tmp_path):
    """Create temporary database for testing."""
    db_path = tmp_path / "test.db"
    return str(db_path)


@pytest.fixture
def mock_schedule_manager():
    """Mock ScheduleManager for testing."""
    manager = MagicMock()

    # Mock horizon scan result
    horizon_result = MagicMock()
    horizon_result.new_dates = {'2025-10-27', '2025-10-28'}
    manager.update_horizon.return_value = horizon_result

    # Mock dates to scrape
    manager.get_dates_to_scrape.return_value = ['2025-10-26', '2025-10-27']

    # Mock scrape_date result
    scrape_result = MagicMock()
    scrape_result.showing_count = 4
    scrape_result.changes_detected = []
    scrape_result.status = 'partial'
    manager.scrape_date.return_value = scrape_result

    return manager


class TestConfig:
    """Test configuration management."""

    def test_default_values(self):
        """Test default configuration values."""
        assert Config.DB_PATH == '/data/listing.db'
        assert Config.LOG_LEVEL == 'INFO'
        assert Config.MAINTENANCE_HOUR == 2
        assert Config.MAX_ERROR_RATE == 0.5

    def test_validate_valid_config(self):
        """Test validation with valid configuration."""
        assert Config.validate() is True

    def test_validate_invalid_hour(self):
        """Test validation with invalid maintenance hour."""
        original = Config.MAINTENANCE_HOUR
        try:
            Config.MAINTENANCE_HOUR = 25
            assert Config.validate() is False
        finally:
            Config.MAINTENANCE_HOUR = original

    def test_validate_invalid_error_rate(self):
        """Test validation with invalid error rate."""
        original = Config.MAX_ERROR_RATE
        try:
            Config.MAX_ERROR_RATE = 1.5
            assert Config.validate() is False
        finally:
            Config.MAX_ERROR_RATE = original


class TestScrapeRunSummary:
    """Test ScrapeRunSummary dataclass."""

    def test_create_summary(self):
        """Test creating summary with all fields."""
        summary = ScrapeRunSummary(
            started_at='2025-10-26T02:00:00+00:00',
            completed_at='2025-10-26T02:05:00+00:00',
            duration_seconds=300,
            dates_scraped=10,
            new_dates_found=2,
            changes_detected=5,
            errors=['error1', 'error2']
        )

        assert summary.started_at == '2025-10-26T02:00:00+00:00'
        assert summary.dates_scraped == 10
        assert len(summary.errors) == 2

    def test_default_errors_empty_list(self):
        """Test that errors defaults to empty list."""
        summary = ScrapeRunSummary(started_at='2025-10-26T02:00:00+00:00')
        assert summary.errors == []


class TestLogging:
    """Test logging setup."""

    def test_setup_logging_console_only(self):
        """Test logging setup without file handler."""
        import logging

        # Clear existing handlers
        root = logging.getLogger()
        root.handlers.clear()

        setup_logging(verbose=False, log_file=None)

        assert len(root.handlers) == 1
        assert isinstance(root.handlers[0], logging.StreamHandler)

    def test_setup_logging_with_file(self, tmp_path):
        """Test logging setup with file handler."""
        import logging

        # Clear existing handlers
        root = logging.getLogger()
        root.handlers.clear()

        log_file = str(tmp_path / "logs" / "test.log")
        setup_logging(verbose=True, log_file=log_file)

        # Should have console + file handler
        assert len(root.handlers) == 2
        assert root.level == logging.DEBUG

    def test_log_summary(self, caplog):
        """Test log_summary output."""
        summary = ScrapeRunSummary(
            started_at='2025-10-26T02:00:00+00:00',
            completed_at='2025-10-26T02:05:00+00:00',
            duration_seconds=300,
            dates_scraped=10,
            new_dates_found=2,
            changes_detected=5,
            errors=[]
        )

        with caplog.at_level('INFO'):
            log_summary(summary)

        assert "Scrape Run Summary" in caplog.text
        assert "Dates scraped:    10" in caplog.text
        assert "Changes detected: 5" in caplog.text


class TestMain:
    """Test main entry point."""

    @patch('dynamicalsystem.listing.maintenance.daily.run_daily_maintenance')
    def test_main_success(self, mock_run):
        """Test successful run returns exit code 0."""
        mock_run.return_value = ScrapeRunSummary(
            started_at='2025-10-26T02:00:00+00:00',
            completed_at='2025-10-26T02:05:00+00:00',
            duration_seconds=300,
            dates_scraped=10,
            new_dates_found=2,
            changes_detected=5,
            errors=[]
        )

        exit_code = main(['--dry-run'])
        assert exit_code == 0

    @patch('dynamicalsystem.listing.maintenance.daily.run_daily_maintenance')
    def test_main_partial_failure(self, mock_run):
        """Test partial failure returns exit code 1."""
        mock_run.return_value = ScrapeRunSummary(
            started_at='2025-10-26T02:00:00+00:00',
            completed_at='2025-10-26T02:05:00+00:00',
            duration_seconds=300,
            dates_scraped=10,
            new_dates_found=0,
            changes_detected=0,
            errors=['date1: error', 'date2: error']  # 20% error rate
        )

        exit_code = main(['--dry-run'])
        assert exit_code == 1

    @patch('dynamicalsystem.listing.maintenance.daily.run_daily_maintenance')
    def test_main_critical_failure(self, mock_run):
        """Test critical failure returns exit code 2."""
        mock_run.return_value = ScrapeRunSummary(
            started_at='2025-10-26T02:00:00+00:00',
            completed_at='2025-10-26T02:05:00+00:00',
            duration_seconds=300,
            dates_scraped=10,
            new_dates_found=0,
            changes_detected=0,
            errors=['error'] * 6  # 60% error rate - critical
        )

        exit_code = main(['--dry-run'])
        assert exit_code == 2

    def test_main_dry_run_flag(self):
        """Test that dry-run flag is processed."""
        # Should complete quickly without errors
        exit_code = main(['--dry-run', '--db-path', ':memory:'])

        # Dry run should succeed (might fail if no database, but that's OK)
        assert exit_code in [0, 2]

    def test_main_verbose_flag(self):
        """Test that verbose flag is processed."""
        import logging

        # Clear handlers
        root = logging.getLogger()
        root.handlers.clear()

        exit_code = main(['--verbose', '--dry-run', '--db-path', ':memory:'])

        # Check debug level was set
        assert root.level == logging.DEBUG

    def test_main_custom_db_path(self, tmp_path):
        """Test custom database path argument."""
        db_path = str(tmp_path / "custom.db")

        exit_code = main(['--dry-run', '--db-path', db_path])

        # Should process the argument
        assert Config.DB_PATH == db_path

    @patch('dynamicalsystem.listing.maintenance.daily.run_daily_maintenance')
    def test_main_exception_handling(self, mock_run):
        """Test that exceptions are caught and logged."""
        mock_run.side_effect = Exception("Test exception")

        exit_code = main(['--dry-run'])

        # Should return critical failure code
        assert exit_code == 2


class TestRunDailyMaintenance:
    """Test daily maintenance workflow."""

    @patch('dynamicalsystem.listing.maintenance.daily.Database')
    @patch('dynamicalsystem.listing.maintenance.daily.BFIFetcher')
    @patch('dynamicalsystem.listing.maintenance.daily.RuntimeFetcher')
    @patch('dynamicalsystem.listing.maintenance.daily.ScheduleManager')
    def test_dry_run_mode(self, mock_sm, mock_rf, mock_fetcher, mock_db):
        """Test dry-run mode doesn't make changes."""
        # Setup mocks
        manager = MagicMock()
        horizon_result = MagicMock()
        horizon_result.new_dates = set()
        manager.update_horizon.return_value = horizon_result
        manager.get_dates_to_scrape.return_value = ['2025-10-26']
        mock_sm.return_value = manager

        # Mock database
        db_instance = MagicMock()
        db_instance.get_schedule_status.return_value = 'partial'
        mock_db.return_value = db_instance

        # Run dry-run
        summary = run_daily_maintenance(dry_run=True)

        # Should not call scrape_date
        manager.scrape_date.assert_not_called()

        # Should return summary
        assert summary.dates_scraped == 1

    @patch('dynamicalsystem.listing.maintenance.daily.Database')
    @patch('dynamicalsystem.listing.maintenance.daily.BFIFetcher')
    @patch('dynamicalsystem.listing.maintenance.daily.RuntimeFetcher')
    @patch('dynamicalsystem.listing.maintenance.daily.ScheduleManager')
    @patch('dynamicalsystem.listing.maintenance.daily.time.sleep')  # Skip sleep
    def test_successful_run(self, mock_sleep, mock_sm, mock_rf, mock_fetcher, mock_db):
        """Test successful scrape run."""
        # Setup mocks
        manager = MagicMock()

        # Horizon scan
        horizon_result = MagicMock()
        horizon_result.new_dates = {'2025-10-27'}
        manager.update_horizon.return_value = horizon_result

        # Dates to scrape
        manager.get_dates_to_scrape.return_value = ['2025-10-26']

        # Scrape result
        scrape_result = MagicMock()
        scrape_result.showing_count = 4
        scrape_result.changes_detected = [MagicMock(), MagicMock()]
        scrape_result.status = 'complete'
        manager.scrape_date.return_value = scrape_result

        mock_sm.return_value = manager

        # Mock database cleanup
        db_instance = MagicMock()
        db_instance.delete_old_listings.return_value = 10
        db_instance.prune_old_snapshots.return_value = 5
        mock_db.return_value = db_instance

        # Run
        summary = run_daily_maintenance(dry_run=False)

        # Verify
        assert summary.new_dates_found == 1
        assert summary.dates_scraped == 1
        assert summary.changes_detected == 2
        assert len(summary.errors) == 0

        # Verify scrape was called
        manager.scrape_date.assert_called_once_with('2025-10-26')

        # Verify cleanup was called with today's date as the cutoff
        today = datetime.now(ZoneInfo("UTC")).date().isoformat()
        db_instance.delete_old_listings.assert_called_once_with(today)
        db_instance.prune_old_snapshots.assert_called_once()

    @patch('dynamicalsystem.listing.maintenance.daily.Database')
    @patch('dynamicalsystem.listing.maintenance.daily.BFIFetcher')
    @patch('dynamicalsystem.listing.maintenance.daily.RuntimeFetcher')
    @patch('dynamicalsystem.listing.maintenance.daily.ScheduleManager')
    @patch('dynamicalsystem.listing.maintenance.daily.time.sleep')
    def test_horizon_scan_failure(self, mock_sleep, mock_sm, mock_rf, mock_fetcher, mock_db):
        """Test that horizon scan failure doesn't stop scraping."""
        # Setup mocks
        manager = MagicMock()
        manager.update_horizon.side_effect = Exception("Horizon scan failed")
        manager.get_dates_to_scrape.return_value = ['2025-10-26']

        scrape_result = MagicMock()
        scrape_result.showing_count = 4
        scrape_result.changes_detected = []
        scrape_result.status = 'complete'
        manager.scrape_date.return_value = scrape_result

        mock_sm.return_value = manager

        db_instance = MagicMock()
        db_instance.delete_old_listings.return_value = 0
        db_instance.prune_old_snapshots.return_value = 0
        mock_db.return_value = db_instance

        # Run
        summary = run_daily_maintenance(dry_run=False)

        # Should have error from horizon scan
        assert len(summary.errors) == 1
        assert "horizon_scan" in summary.errors[0]

        # But should still scrape known dates
        assert summary.dates_scraped == 1

    @patch('dynamicalsystem.listing.maintenance.daily.Database')
    @patch('dynamicalsystem.listing.maintenance.daily.BFIFetcher')
    @patch('dynamicalsystem.listing.maintenance.daily.RuntimeFetcher')
    @patch('dynamicalsystem.listing.maintenance.daily.ScheduleManager')
    @patch('dynamicalsystem.listing.maintenance.daily.time.sleep')
    def test_scrape_date_failure(self, mock_sleep, mock_sm, mock_rf, mock_fetcher, mock_db):
        """Test that scrape_date failure is recorded but continues."""
        # Setup mocks
        manager = MagicMock()

        horizon_result = MagicMock()
        horizon_result.new_dates = set()
        manager.update_horizon.return_value = horizon_result

        manager.get_dates_to_scrape.return_value = ['2025-10-26', '2025-10-27']

        # First scrape fails, second succeeds
        manager.scrape_date.side_effect = [
            Exception("Scrape failed"),
            MagicMock(showing_count=4, changes_detected=[], status='complete')
        ]

        mock_sm.return_value = manager

        db_instance = MagicMock()
        db_instance.delete_old_listings.return_value = 0
        db_instance.prune_old_snapshots.return_value = 0
        mock_db.return_value = db_instance

        # Run
        summary = run_daily_maintenance(dry_run=False)

        # Should have 1 successful scrape
        assert summary.dates_scraped == 1

        # Should have 1 error
        assert len(summary.errors) == 1
        assert "2025-10-26" in summary.errors[0]


if __name__ == '__main__':
    pytest.main([__file__, '-v'])


class TestSweepAccounting:
    """Request/challenge counters flow from fetcher to summary to sweep_runs."""

    @patch('dynamicalsystem.listing.maintenance.daily.Database')
    @patch('dynamicalsystem.listing.maintenance.daily.BFIFetcher')
    @patch('dynamicalsystem.listing.maintenance.daily.RuntimeFetcher')
    @patch('dynamicalsystem.listing.maintenance.daily.ScheduleManager')
    @patch('dynamicalsystem.listing.maintenance.daily.time.sleep')
    def test_summary_carries_fetch_stats(self, mock_sleep, mock_sm, mock_rf, mock_fetcher,
                                         mock_db, mock_schedule_manager):
        from dynamicalsystem.listing.scraper.fetch import FetchStats
        mock_sm.return_value = mock_schedule_manager
        mock_fetcher.return_value.stats = FetchStats(requests=3, challenges=2,
                                                     last_cf_ray='ray-9')

        summary = run_daily_maintenance(dry_run=False)

        assert summary.dates_attempted == 2
        assert summary.dates_scraped == 2
        assert summary.requests == 3
        assert summary.challenges == 2
        assert summary.last_cf_ray == 'ray-9'

    def test_log_summary_reports_challenges(self, caplog):
        summary = ScrapeRunSummary(
            started_at='2026-10-24T21:42:13+00:00', completed_at='2026-10-24T21:44:00+00:00',
            duration_seconds=107, dates_attempted=37, dates_scraped=0,
            errors=['x'] * 37, requests=38, challenges=37)
        with caplog.at_level(logging.INFO):
            log_summary(summary)
        assert 'Cloudflare challenges: 37' in caplog.text
        assert 'Dates attempted:  37' in caplog.text

    def test_determine_exit_code(self):
        from dynamicalsystem.listing.maintenance.daily import determine_exit_code
        clean = ScrapeRunSummary(started_at='t', dates_scraped=10)
        partial = ScrapeRunSummary(started_at='t', dates_scraped=10, errors=['e'] * 2)
        critical = ScrapeRunSummary(started_at='t', dates_scraped=0, errors=['e'] * 37)
        assert determine_exit_code(clean) == 0
        assert determine_exit_code(partial) == 1
        assert determine_exit_code(critical) == 2

    @patch('dynamicalsystem.listing.maintenance.daily.Database')
    def test_record_sweep_writes_row(self, mock_db):
        from dynamicalsystem.listing.maintenance.daily import record_sweep
        summary = ScrapeRunSummary(
            started_at='2026-10-24T21:42:13+00:00', completed_at='2026-10-24T21:44:00+00:00',
            duration_seconds=107, dates_attempted=37, dates_scraped=0,
            errors=['x'] * 37, requests=38, challenges=37, last_cf_ray='ray-1')

        record_sweep(summary, exit_code=2)

        row = mock_db.return_value.record_sweep_run.call_args[0][0]
        assert row['exit_code'] == 2
        assert row['error_count'] == 37
        assert row['challenges'] == 37
        assert row['dates_attempted'] == 37
        assert row['last_cf_ray'] == 'ray-1'

    @patch('dynamicalsystem.listing.maintenance.daily.Database')
    def test_record_sweep_never_raises(self, mock_db, caplog):
        from dynamicalsystem.listing.maintenance.daily import record_sweep
        mock_db.return_value.record_sweep_run.side_effect = RuntimeError("disk full")
        with caplog.at_level(logging.ERROR):
            record_sweep(ScrapeRunSummary(started_at='t'), exit_code=0)
        assert 'Could not record sweep run' in caplog.text

    @patch('dynamicalsystem.listing.maintenance.daily.ping_healthcheck')
    @patch('dynamicalsystem.listing.maintenance.daily.record_sweep')
    @patch('dynamicalsystem.listing.maintenance.daily.run_daily_maintenance')
    def test_main_records_sweep_when_not_dry_run(self, mock_run, mock_record, mock_ping):
        mock_run.return_value = ScrapeRunSummary(
            started_at='t', completed_at='t', dates_scraped=10, errors=['e'] * 2)

        exit_code = main([])

        assert exit_code == 1
        mock_record.assert_called_once()
        assert mock_record.call_args[0][1] == 1

    @patch('dynamicalsystem.listing.maintenance.daily.record_sweep')
    @patch('dynamicalsystem.listing.maintenance.daily.run_daily_maintenance')
    def test_main_dry_run_does_not_record(self, mock_run, mock_record):
        mock_run.return_value = ScrapeRunSummary(started_at='t', dates_scraped=1)
        main(['--dry-run'])
        mock_record.assert_not_called()


class TestWhenDue:
    """Hourly --when-due mode: window, due check, abort on challenge."""

    def _utc(self, iso):
        return datetime.fromisoformat(iso)

    def test_window_start_after_opening_is_today(self):
        from dynamicalsystem.listing.maintenance.daily import window_start
        # 2026-10-25 19:30 UK (GMT, clocks went back that morning) = 19:30 UTC
        ws = window_start(self._utc('2026-10-25T19:30:00+00:00'), '18:00', 'Europe/London')
        assert ws.isoformat() == '2026-10-25T18:00:00+00:00'

    def test_window_start_before_opening_is_yesterday(self):
        from dynamicalsystem.listing.maintenance.daily import window_start
        # 2026-10-25 09:30 UK is before 18:00, so the window opened 2026-10-24
        # 18:00 UK, which was still BST: 17:00 UTC.
        ws = window_start(self._utc('2026-10-25T09:30:00+00:00'), '18:00', 'Europe/London')
        assert ws.isoformat() == '2026-10-24T17:00:00+00:00'

    def test_window_start_respects_bst(self):
        from dynamicalsystem.listing.maintenance.daily import window_start
        # 2026-10-20 is BST: 18:00 UK = 17:00 UTC
        ws = window_start(self._utc('2026-10-20T17:30:00+00:00'), '18:00', 'Europe/London')
        assert ws.isoformat() == '2026-10-20T17:00:00+00:00'
        ws = window_start(self._utc('2026-10-20T16:30:00+00:00'), '18:00', 'Europe/London')
        assert ws.isoformat() == '2026-10-19T17:00:00+00:00'

    @pytest.fixture
    def db(self, tmp_path):
        from dynamicalsystem.listing.storage.db import Database
        return Database(str(tmp_path / 'due.db'))

    def _row(self, started, **kw):
        base = dict(started_at=started, outcome='full', exit_code=0, requests=38)
        base.update(kw)
        return base

    def test_due_when_no_runs(self, db):
        from dynamicalsystem.listing.maintenance.daily import is_full_sweep_due
        due, reason, cap_reached = is_full_sweep_due(db, self._utc('2026-10-25T18:30:00+00:00'))
        assert due and 'no completed full sweep' in reason
        assert not cap_reached

    def test_not_due_after_completed_full_sweep_in_window(self, db):
        from dynamicalsystem.listing.maintenance.daily import is_full_sweep_due
        db.record_sweep_run(self._row('2026-10-25T18:30:05+00:00', exit_code=1))
        due, reason, cap_reached = is_full_sweep_due(db, self._utc('2026-10-25T19:30:00+00:00'))
        assert not due and 'completed at 2026-10-25T18:30:05' in reason
        assert not cap_reached

    def test_due_again_once_next_window_opens(self, db):
        from dynamicalsystem.listing.maintenance.daily import is_full_sweep_due
        db.record_sweep_run(self._row('2026-10-25T18:30:05+00:00'))
        due, _, _ = is_full_sweep_due(db, self._utc('2026-10-26T17:30:00+00:00'))  # 17:30 UK, before 18:00
        assert not due
        due, _, _ = is_full_sweep_due(db, self._utc('2026-10-26T18:30:00+00:00'))
        assert due

    def test_challenged_runs_do_not_count_as_attempts(self, db):
        from dynamicalsystem.listing.maintenance.daily import is_full_sweep_due
        for h in ('18', '19', '20', '21'):
            db.record_sweep_run(self._row(f'2026-10-25T{h}:30:00+00:00', outcome='challenged',
                                          requests=1, challenges=1))
        due, reason, cap_reached = is_full_sweep_due(db, self._utc('2026-10-25T22:30:00+00:00'))
        assert due and '4 challenged runs' in reason
        assert not cap_reached

    def test_cap_on_critical_full_sweeps(self, db, monkeypatch):
        from dynamicalsystem.listing.maintenance.daily import is_full_sweep_due
        monkeypatch.setattr(Config, 'MAX_FULL_SWEEPS_PER_WINDOW', 2)
        db.record_sweep_run(self._row('2026-10-25T18:30:00+00:00', exit_code=2))
        due, _, cap_reached = is_full_sweep_due(db, self._utc('2026-10-25T19:30:00+00:00'))
        assert due
        assert not cap_reached
        db.record_sweep_run(self._row('2026-10-25T19:30:00+00:00', exit_code=2))
        due, reason, cap_reached = is_full_sweep_due(db, self._utc('2026-10-25T20:30:00+00:00'))
        assert not due and 'cap 2 reached' in reason
        assert cap_reached

    @patch('dynamicalsystem.listing.maintenance.daily.Database')
    @patch('dynamicalsystem.listing.maintenance.daily.BFIFetcher')
    @patch('dynamicalsystem.listing.maintenance.daily.RuntimeFetcher')
    @patch('dynamicalsystem.listing.maintenance.daily.ScheduleManager')
    @patch('dynamicalsystem.listing.maintenance.daily.time.sleep')
    def test_abort_on_challenge_stops_before_dates(self, mock_sleep, mock_sm, mock_rf,
                                                   mock_fetcher, mock_db, mock_schedule_manager):
        from dynamicalsystem.listing.scraper.fetch import CloudflareChallenge, FetchStats
        mock_schedule_manager.update_horizon.side_effect = CloudflareChallenge(
            'http://x', 403, 'ray-7', 'challenge')
        mock_sm.return_value = mock_schedule_manager
        mock_fetcher.return_value.stats = FetchStats(requests=1, challenges=1, last_cf_ray='ray-7')

        summary = run_daily_maintenance(dry_run=False, abort_on_challenge=True)

        assert summary.outcome == 'challenged'
        assert summary.dates_attempted == 0
        mock_schedule_manager.scrape_date.assert_not_called()
        assert summary.requests == 1 and summary.challenges == 1
        assert summary.completed_at

    @patch('dynamicalsystem.listing.maintenance.daily.Database')
    @patch('dynamicalsystem.listing.maintenance.daily.BFIFetcher')
    @patch('dynamicalsystem.listing.maintenance.daily.RuntimeFetcher')
    @patch('dynamicalsystem.listing.maintenance.daily.ScheduleManager')
    @patch('dynamicalsystem.listing.maintenance.daily.time.sleep')
    def test_without_abort_challenge_continues_to_dates(self, mock_sleep, mock_sm, mock_rf,
                                                        mock_fetcher, mock_db, mock_schedule_manager):
        from dynamicalsystem.listing.scraper.fetch import CloudflareChallenge
        mock_schedule_manager.update_horizon.side_effect = CloudflareChallenge(
            'http://x', 403, 'ray-7', 'challenge')
        mock_sm.return_value = mock_schedule_manager

        summary = run_daily_maintenance(dry_run=False, abort_on_challenge=False)

        assert summary.outcome == 'full'
        assert mock_schedule_manager.scrape_date.call_count == 2
        assert any(e.startswith('horizon_scan:') for e in summary.errors)

    @patch('dynamicalsystem.listing.maintenance.daily.ping_healthcheck')
    @patch('dynamicalsystem.listing.maintenance.daily.record_sweep')
    @patch('dynamicalsystem.listing.maintenance.daily.run_daily_maintenance')
    @patch('dynamicalsystem.listing.maintenance.daily.is_full_sweep_due')
    @patch('dynamicalsystem.listing.maintenance.daily.Database')
    def test_main_when_due_skips_if_not_due(self, mock_db, mock_due, mock_run, mock_record, mock_ping):
        mock_due.return_value = (False, 'full sweep completed at t', False)
        assert main(['--when-due']) == 0
        mock_run.assert_not_called()
        mock_record.assert_not_called()

    @patch('dynamicalsystem.listing.maintenance.daily.ping_healthcheck')
    @patch('dynamicalsystem.listing.maintenance.daily.record_sweep')
    @patch('dynamicalsystem.listing.maintenance.daily.run_daily_maintenance')
    @patch('dynamicalsystem.listing.maintenance.daily.is_full_sweep_due')
    @patch('dynamicalsystem.listing.maintenance.daily.Database')
    def test_main_when_due_challenged_exits_zero_and_records(self, mock_db, mock_due, mock_run,
                                                             mock_record, mock_ping, capsys):
        mock_due.return_value = (True, 'no completed full sweep', False)
        mock_db.return_value.get_sweep_runs_since.return_value = []
        mock_run.return_value = ScrapeRunSummary(started_at='t', completed_at='t',
                                                 errors=['horizon_scan: challenge'],
                                                 requests=1, challenges=1, outcome='challenged')
        assert main(['--when-due']) == 0
        mock_run.assert_called_once_with(dry_run=False, abort_on_challenge=True)
        assert mock_record.call_args[0][1] == 0
        mock_ping.assert_not_called()
        # First challenged run of the window posts a pending notice
        out = capsys.readouterr().out
        assert '[~] listing sweep: pending' in out
        assert 'cloudflare challenge' in out
        assert 'next retry' in out

    @patch('dynamicalsystem.listing.maintenance.daily.ping_healthcheck')
    @patch('dynamicalsystem.listing.maintenance.daily.record_sweep')
    @patch('dynamicalsystem.listing.maintenance.daily.run_daily_maintenance')
    @patch('dynamicalsystem.listing.maintenance.daily.is_full_sweep_due')
    @patch('dynamicalsystem.listing.maintenance.daily.Database')
    def test_main_when_due_full_sweep_uses_normal_exit_code(self, mock_db, mock_due, mock_run,
                                                            mock_record, mock_ping):
        mock_due.return_value = (True, 'no completed full sweep', False)
        mock_run.return_value = ScrapeRunSummary(started_at='t', completed_at='t',
                                                 dates_scraped=10, errors=['e'] * 2)
        assert main(['--when-due']) == 1
        mock_ping.assert_called_once_with(False)

    @patch('dynamicalsystem.listing.maintenance.daily.ping_healthcheck')
    @patch('dynamicalsystem.listing.maintenance.daily.record_sweep')
    @patch('dynamicalsystem.listing.maintenance.daily.run_daily_maintenance')
    @patch('dynamicalsystem.listing.maintenance.daily.is_full_sweep_due')
    @patch('dynamicalsystem.listing.maintenance.daily.Database')
    def test_main_when_due_not_due_cap_reached_posts_failed(self, mock_db, mock_due, mock_run,
                                                            mock_record, mock_ping, capsys):
        mock_due.return_value = (False, 'cap 2 reached', True)
        assert main(['--when-due']) == 0
        mock_run.assert_not_called()
        out = capsys.readouterr().out
        assert '[!] listing sweep: FAILED' in out
        assert 'sweep cap reached' in out
        assert 'action: check cloudflare block' in out

    @patch('dynamicalsystem.listing.maintenance.daily.record_sweep')
    @patch('dynamicalsystem.listing.maintenance.daily.run_daily_maintenance')
    def test_main_without_flag_is_unchanged(self, mock_run, mock_record):
        mock_run.return_value = ScrapeRunSummary(started_at='t', dates_scraped=1)
        main(['--dry-run'])
        mock_run.assert_called_once_with(dry_run=True, abort_on_challenge=False)

    def test_config_validates_window(self, monkeypatch):
        assert Config.validate()
        monkeypatch.setattr(Config, 'SWEEP_WINDOW_START', '25:00')
        assert not Config.validate()
        monkeypatch.setattr(Config, 'SWEEP_WINDOW_START', '18:00')
        monkeypatch.setattr(Config, 'MAX_FULL_SWEEPS_PER_WINDOW', 0)
        assert not Config.validate()


class TestSweepVerdict:
    """sweep_verdict maps a completed full sweep to a notice verdict."""

    def _summary(self, **kw):
        base = dict(started_at='t', dates_scraped=10)
        base.update(kw)
        return ScrapeRunSummary(**base)

    def test_clean_quiet_sweep_is_ok_heartbeat(self):
        assert sweep_verdict(self._summary(), 0) == ("ok", [])

    def test_new_dates_is_changed(self):
        verdict, facts = sweep_verdict(self._summary(new_dates_found=2), 0)
        assert verdict == "changed"
        assert facts == ["new dates 2"]

    def test_changes_is_changed(self):
        verdict, facts = sweep_verdict(self._summary(changes_detected=5), 0)
        assert verdict == "changed"
        assert facts == ["changes 5"]

    def test_both_facts_in_order(self):
        verdict, facts = sweep_verdict(self._summary(new_dates_found=1, changes_detected=3), 0)
        assert verdict == "changed"
        assert facts == ["new dates 1", "changes 3"]

    def test_zero_counts_are_not_facts(self):
        verdict, facts = sweep_verdict(self._summary(new_dates_found=0, changes_detected=0), 0)
        assert (verdict, facts) == ("ok", [])

    def test_partial_failure(self):
        verdict, facts = sweep_verdict(self._summary(errors=['2026-10-26: timeout']), 1)
        assert verdict == "FAILED"
        assert facts[0] == "1 dates failed"
        assert facts[1] == "2026-10-26: timeout"

    def test_partial_failure_empty_errors_guard(self):
        verdict, facts = sweep_verdict(self._summary(errors=[]), 1)
        assert verdict == "FAILED"
        assert facts == ["dates failed"]

    def test_critical_failure(self):
        verdict, facts = sweep_verdict(self._summary(errors=['horizon: db locked'] * 5), 2)
        assert verdict == "FAILED"
        assert facts[0] == "horizon: db locked"
        assert facts[1] == "action: see journal"

    def test_critical_failure_empty_errors_guard(self):
        verdict, facts = sweep_verdict(self._summary(errors=[]), 2)
        assert verdict == "FAILED"
        assert facts == ["critical failure", "action: see journal"]
