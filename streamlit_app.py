import json
import os
from urllib.error import HTTPError, URLError
from urllib.request import Request, urlopen

import streamlit as st


class IntegrationPlatformApiError(Exception):
    pass


def api_request(method: str, path: str, payload: dict | None = None, token: str | None = None):
    base_url = os.getenv(
        "ENTERPRISE_INTEGRATION_PLATFORM_API_URL",
        "http://localhost:8000",
    ).rstrip("/")
    body = json.dumps(payload).encode("utf-8") if payload is not None else None
    headers = {"Content-Type": "application/json"}
    if token:
        headers["Authorization"] = f"Bearer {token}"
    request = Request(f"{base_url}{path}", data=body, method=method, headers=headers)
    try:
        with urlopen(request, timeout=10) as response:
            if response.status == 204:
                return None
            return json.loads(response.read())
    except HTTPError as exc:
        try:
            detail = json.loads(exc.read()).get("detail", str(exc))
        except (json.JSONDecodeError, AttributeError):
            detail = str(exc)
        raise IntegrationPlatformApiError(f"API returned {exc.code}: {detail}") from exc
    except URLError as exc:
        raise IntegrationPlatformApiError(
            f"Could not connect to Enterprise Integration Platform: {exc.reason}"
        ) from exc


def login() -> None:
    st.subheader("Sign in")
    with st.form("relay_login"):
        email = st.text_input("Email")
        password = st.text_input("Password", type="password")
        submitted = st.form_submit_button("Sign in", use_container_width=True)
    if submitted:
        try:
            result = api_request("POST", "/auth/login", {"email": email, "password": password})
        except IntegrationPlatformApiError as exc:
            st.error(str(exc))
        else:
            st.session_state["relay_token"] = result["access_token"]
            st.session_state["relay_role"] = result["role"]
            st.session_state["relay_email"] = result["email"]
            st.rerun()


def main() -> None:
    st.set_page_config(page_title="Enterprise Integration Platform", layout="wide")
    st.title("Enterprise Integration Platform")
    st.caption("Enterprise integration routing, delivery retries, and auditability")

    if "relay_token" not in st.session_state:
        login()
        return

    token = st.session_state["relay_token"]
    col1, col2 = st.columns([5, 1])
    with col1:
        st.caption(f'{st.session_state["relay_email"]} ({st.session_state["relay_role"]})')
    with col2:
        if st.button("Sign out"):
            for key in ("relay_token", "relay_role", "relay_email"):
                st.session_state.pop(key, None)
            st.rerun()

    try:
        integrations = api_request("GET", "/integrations", token=token)
        deliveries = api_request("GET", "/deliveries", token=token)
        audit = api_request("GET", "/audit", token=token)
        metrics = api_request("GET", "/analytics", token=token)
    except IntegrationPlatformApiError as exc:
        st.error(str(exc))
        return

    overview, delivery_tab, audit_tab = st.tabs(["Overview", "Deliveries", "Audit"])
    with overview:
        cols = st.columns(4)
        cols[0].metric("Integrations", metrics["total_integrations"])
        cols[1].metric("Active", metrics["active_integrations"])
        cols[2].metric("Deliveries", metrics["total_deliveries"])
        cols[3].metric("Success rate", f'{metrics["success_rate"]:.1f}%')
        st.subheader("Delivery status")
        st.bar_chart(metrics["status_counts"])

    with delivery_tab:
        if not deliveries:
            st.info("No deliveries have been recorded.")
        for delivery in deliveries:
            with st.expander(
                f'{delivery["integration_name"]} - {delivery["external_id"]}'
            ):
                st.caption(
                    f'Status: {delivery["status"]} | Attempts: '
                    f'{delivery["attempts"]}/{delivery["max_attempts"]}'
                )
                st.code(delivery["payload"], language="json")
                if delivery["error"]:
                    st.error(delivery["error"])
                if st.session_state["relay_role"] in {"admin", "operator"}:
                    if st.button("Record failure", key=f'fail_{delivery["id"]}'):
                        try:
                            api_request(
                                "POST",
                                f'/deliveries/{delivery["id"]}/attempt',
                                {"succeeded": False, "error": "Manual delivery test failure"},
                                token,
                            )
                        except IntegrationPlatformApiError as exc:
                            st.error(str(exc))
                        else:
                            st.rerun()

    with audit_tab:
        st.subheader("Audit trail")
        if audit:
            st.dataframe(audit, use_container_width=True, hide_index=True)
        else:
            st.info("No audit events.")


if __name__ == "__main__":
    main()
