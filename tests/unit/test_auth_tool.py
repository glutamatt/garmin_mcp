"""Unit tests for auth_tool.login: a direct garth login, no network beyond Garmin."""

from unittest.mock import MagicMock, patch

from garminconnect import GarminConnectAuthenticationError
from garth.exc import GarthHTTPError

from garmin_mcp.auth_tool import login


def _garmin(display_name="a1b2-uuid", full_name="Runner Name", tokens="b64-garth-blob"):
    client = MagicMock()
    client.display_name = display_name
    client.get_full_name.return_value = full_name
    client.garth.dumps.return_value = tokens
    return client


def _http_error(status: int) -> GarthHTTPError:
    return GarthHTTPError(msg=f"{status} Client Error", error=Exception(f"{status} Client Error"))


class TestLogin:
    def test_success_returns_the_garth_tokens(self):
        client = _garmin()
        with patch("garmin_mcp.auth_tool.Garmin", return_value=client) as garmin:
            result = login("runner@example.com", "secret")

        garmin.assert_called_once_with(email="runner@example.com", password="secret", is_cn=False)
        client.login.assert_called_once_with()
        assert result == {
            "success": True,
            "message": "Login successful",
            "user_id": "runner_at_example_com",
            "display_name": "a1b2-uuid",
            "full_name": "Runner Name",
            "tokens": "b64-garth-blob",
        }

    def test_custom_user_id(self):
        with patch("garmin_mcp.auth_tool.Garmin", return_value=_garmin()):
            assert login("runner@example.com", "secret", user_id="u1")["user_id"] == "u1"

    def test_no_other_http_call_than_garmin(self):
        """The login talks to Garmin only (no residential proxy in front)."""
        with patch("garmin_mcp.auth_tool.Garmin", return_value=_garmin()), \
             patch("requests.Session.request") as http:
            assert login("runner@example.com", "secret")["success"] is True
        assert http.call_count == 0, http.call_args_list

    def test_wrong_password(self):
        client = _garmin()
        client.login.side_effect = GarminConnectAuthenticationError("Invalid credentials")
        with patch("garmin_mcp.auth_tool.Garmin", return_value=client):
            result = login("runner@example.com", "bad")
        assert result["success"] is False
        assert result["error_category"] == "invalid_credentials"

    def test_mfa(self):
        client = _garmin()
        client.login.side_effect = GarminConnectAuthenticationError("MFA code required")
        with patch("garmin_mcp.auth_tool.Garmin", return_value=client):
            result = login("runner@example.com", "secret")
        assert result["error_category"] == "mfa_required"
        assert result["mfa_required"] is True

    def test_rate_limited(self):
        client = _garmin()
        client.login.side_effect = _http_error(429)
        with patch("garmin_mcp.auth_tool.Garmin", return_value=client):
            assert login("runner@example.com", "secret")["error_category"] == "rate_limited"

    def test_blocked_by_garmin(self):
        client = _garmin()
        client.login.side_effect = _http_error(403)
        with patch("garmin_mcp.auth_tool.Garmin", return_value=client):
            result = login("runner@example.com", "secret")
        assert result["error_category"] == "location_blocked"
        assert "connector" not in result["details"]["solution"]
