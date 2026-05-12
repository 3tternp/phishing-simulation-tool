import pytest
from fastapi import HTTPException

from app.services.safety import assert_no_sensitive_metadata, assert_safe_email_template


def test_rejects_password_metadata():
    with pytest.raises(HTTPException):
        assert_no_sensitive_metadata({"password": "should-never-be-accepted"})


def test_rejects_nested_token_metadata():
    with pytest.raises(HTTPException):
        assert_no_sensitive_metadata({"form": {"access_token": "abc"}})


def test_allows_safe_interaction_metadata():
    assert_no_sensitive_metadata({"button": "continue", "viewport": "desktop"})


def test_rejects_template_requesting_password():
    with pytest.raises(HTTPException):
        assert_safe_email_template("Action required", "Please enter your password to continue.")
