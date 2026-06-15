*** Settings ***
Documentation    Shared NDFC auth + REST session keywords for VXLAN EVPN intent checks.
...              Plain Robot (no Jinja) — passes through nac-test rendering unchanged
...              into output/common/ndfc_session.resource.
Library          RequestsLibrary
Library          JMESPathLibrary
Library          JSONLibrary
Library          String
Library          Collections

*** Variables ***
# Read live from the environment at run time. --render-only never evaluates these,
# so generation works with no NDFC and no credentials present.
${NDFC_URL}         %{NDFC_URL}
${NDFC_USERNAME}    %{NDFC_USERNAME}
${NDFC_PASSWORD}    %{NDFC_PASSWORD}
${NDFC_DOMAIN}      %{NDFC_DOMAIN=local}        # default-value syntax: domain optional
${NDFC_VERIFY_SSL}  ${FALSE}                    # self-signed by default; override per env
${NDFC_SESSION}     ndfc                        # RequestsLibrary session alias

*** Keywords ***
Login To NDFC
    [Documentation]    POST /login, store jwttoken as a SUITE variable for reuse.
    ${body}=    Create Dictionary
    ...    userName=${NDFC_USERNAME}    userPasswd=${NDFC_PASSWORD}    domain=${NDFC_DOMAIN}
    ${resp}=    POST    ${NDFC_URL}/login    json=${body}    verify=${NDFC_VERIFY_SSL}
    ...    expected_status=200
    # Get Value From Json returns a list of matches; take element 0.
    ${token}=    Get Value From Json    ${resp.json()}    $.jwttoken
    Set Suite Variable    ${NDFC_TOKEN}    ${token}[0]
    RETURN    ${token}[0]

Create NDFC Session
    [Documentation]    Create a reusable RequestsLibrary session carrying the auth header.
    ...                If you get 401s on intent endpoints despite a good /login, switch
    ...                the header to cookie form: Create Dictionary AuthCookie=${NDFC_TOKEN}
    Login To NDFC
    ${headers}=    Create Dictionary
    ...    Authorization=Bearer ${NDFC_TOKEN}    Content-Type=application/json
    Create Session    ${NDFC_SESSION}    ${NDFC_URL}
    ...    headers=${headers}    verify=${NDFC_VERIFY_SSL}    disable_warnings=1

NDFC Get
    [Documentation]    GET against the authenticated session; returns parsed JSON.
    [Arguments]    ${path}
    ${resp}=    GET On Session    ${NDFC_SESSION}    ${path}    expected_status=200
    RETURN    ${resp.json()}

Resolve Endpoint
    [Documentation]    Substitute {fabric} in an endpoint path template.
    [Arguments]    ${path}    ${fabric}
    ${path}=    Replace String    ${path}    {fabric}    ${fabric}
    RETURN    ${path}

Open NDFC Connection
    [Documentation]    Single Suite Setup entry point: login + session in one call.
    Create NDFC Session
