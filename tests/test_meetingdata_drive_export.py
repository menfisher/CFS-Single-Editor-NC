import unittest
from unittest.mock import patch

from app.services import google_sync_service as gss


class MeetingDataDriveExportTests(unittest.TestCase):
    def test_upload_pulls_newer_drive_meetingdata_instead_of_overwriting(self) -> None:
        storage = {"meetingdata_current_file_id": "meeting"}
        remote_state = {"meetingdata_sync_revision": 12}

        with (
            patch.object(
                gss,
                "get_google_sync_summary",
                return_value={"state": {"meetingdata_sync_revision": 9}},
            ),
            patch.object(gss, "_get_valid_access_token", return_value=("token", "user@example.com")),
            patch.object(gss, "_ensure_shared_drive_storage", return_value=storage),
            patch.object(gss, "_load_shared_sync_state", return_value=remote_state),
            patch.object(gss, "import_shared_meetingdata_from_google_drive", return_value=True) as import_meetingdata,
            patch.object(gss, "_drive_update_json_file_content") as write_drive,
            patch.object(gss, "_write_shared_sync_state") as write_state,
        ):
            gss.export_shared_meetingdata_to_google_drive()

        import_meetingdata.assert_called_once_with(
            access_token="token",
            storage=storage,
            remote_sync_state=remote_state,
        )
        write_drive.assert_not_called()
        write_state.assert_not_called()

    def test_upload_still_writes_when_local_meetingdata_is_current(self) -> None:
        storage = {"meetingdata_current_file_id": "meeting"}
        remote_state = {"meetingdata_sync_revision": 12}

        with (
            patch.object(
                gss,
                "get_google_sync_summary",
                return_value={"state": {"meetingdata_sync_revision": 12}},
            ),
            patch.object(gss, "_get_valid_access_token", return_value=("token", "user@example.com")),
            patch.object(gss, "_ensure_shared_drive_storage", return_value=storage),
            patch.object(gss, "_load_shared_sync_state", return_value=remote_state),
            patch.object(gss, "import_shared_meetingdata_from_google_drive") as import_meetingdata,
            patch.object(gss, "_next_dataset_sync_revision", return_value=(13, dict(remote_state))),
            patch.object(gss, "build_meetingdata_backup_bytes", create=True),
            patch("app.services.backup_service.build_meetingdata_backup_bytes", return_value=("meetingdata.json", b'{"tables":{}}')),
            patch.object(gss, "_drive_update_json_file_content") as write_drive,
            patch.object(gss, "_write_shared_sync_state"),
            patch.object(gss, "_store_local_sync_revisions"),
            patch.object(gss, "_store_drive_state"),
        ):
            gss.export_shared_meetingdata_to_google_drive()

        import_meetingdata.assert_not_called()
        write_drive.assert_called_once()
