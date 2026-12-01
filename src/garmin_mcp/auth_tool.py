"""
Authentication tool for Garmin MCP server.
Allows login via MCP tool call instead of environment variables.
Stateless: tokens are returned in response for JWT storage, not persisted to disk.

Login: a direct garth login (Garmin SSO), from the server itself.
"""

from garminconnect import Garmin, GarminConnectAuthenticationError
from garth.exc import GarthHTTPError


def login(email: str, password: str, user_id: str = None) -> dict:
    """Authenticate with Garmin Connect and return the garth tokens."""
    user_id = user_id or email.replace("@", "_at_").replace(".", "_")

    try:
        client = Garmin(email=email, password=password, is_cn=False)
        client.login()

        full_name = client.get_full_name()
        display_name = client.display_name

        return {
            "success": True,
            "message": "Login successful",
            "user_id": user_id,
            "display_name": display_name,
            "full_name": full_name,
            "tokens": client.garth.dumps(),
        }

    except GarminConnectAuthenticationError as e:
        error_msg = str(e)
        if "MFA" in error_msg or "code" in error_msg.lower():
            return {
                "success": False,
                "error": "MFA required",
                "error_category": "mfa_required",
                "mfa_required": True,
                "details": {
                    "message": "Your Garmin account has two-factor authentication (MFA) enabled",
                    "context": "MFA requires interactive authentication which cannot be done through the API",
                    "solution": "Disable MFA on your Garmin account or use an app password if available.",
                },
            }
        return {
            "success": False,
            "error": "Invalid email or password",
            "error_category": "invalid_credentials",
            "details": {
                "message": "The email or password you entered is incorrect",
                "context": "Garmin rejected the login credentials",
                "solution": "Double-check your email and password.",
            },
        }

    except GarthHTTPError as e:
        error_msg = str(e)
        if "429" in error_msg:
            return {
                "success": False,
                "error": "Rate limited",
                "error_category": "rate_limited",
                "details": {
                    "message": "Too many login attempts detected by Garmin",
                    "solution": "Wait 10-15 minutes before trying again",
                },
            }
        elif "403" in error_msg:
            return {
                "success": False,
                "error": "Authentication blocked from this location",
                "error_category": "location_blocked",
                "details": {
                    "message": "Garmin refused this login from our server",
                    "solution": "Try again later. If it lasts, Garmin blocks logins from datacenter IPs again.",
                },
            }
        return {
            "success": False,
            "error": f"Authentication error: {error_msg.split(':')[0]}",
            "error_category": "connection_error",
        }

    except Exception as e:
        return {
            "success": False,
            "error": f"Unexpected error: {str(e)}",
            "error_category": "unknown_error",
        }


def register_tools(app):
    """Register authentication tools with the MCP app."""

    @app.tool()
    def garmin_login(email: str, password: str, user_id: str = None) -> dict:
        """
        Login to Garmin Connect. Validates credentials and returns tokens.

        Stateless: the caller keeps the tokens (in its JWT) and sends them with
        each `/cli` request.

        Args:
            email: Your Garmin Connect email address
            password: Your Garmin Connect password
            user_id: Optional custom user ID (defaults to email-based ID)

        Returns:
            Login result with user info or error message
        """
        return login(email, password, user_id)

    @app.tool()
    def garmin_logout() -> dict:
        """
        Logout from the current Garmin session.

        Returns:
            Logout confirmation
        """
        return {
            "success": True,
            "message": "Logged out",
        }

    return app
