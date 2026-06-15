*** Settings ***
Documentation    NDFC — per-switch config-compliance (In-Sync) for fabric {{ fabric.name }}
Resource         ${CURDIR}/../common/ndfc_session.resource
Suite Setup      Open NDFC Connection

*** Variables ***
${SWITCHES_PATH}    {{ ndfc.api_base }}{{ ndfc.endpoints.switches }}
# Config-compliance status field returned per switch by switchesByFabric.
# Adjust if your NDFC build names it differently (e.g. configStatus).
${CC_FIELD}         ccStatus
${CC_IN_SYNC}       In-Sync

*** Test Cases ***
{% for sw in fabric.switches | default([]) %}
Switch {{ sw.hostname }} ({{ sw.serial_number }}) Is In-Sync
    [Documentation]    Fail if NDFC reports pending or out-of-band (out-of-sync) config.
    [Tags]    compliance    intent    {{ fabric.name }}
    ${path}=    Resolve Endpoint    ${SWITCHES_PATH}    {{ fabric.name }}
    ${json}=    NDFC Get    ${path}
    ${status}=    Json Search String    ${json}    [?serialNumber=='{{ sw.serial_number }}'].${CC_FIELD} | [0]
    Should Be Equal As Strings    ${status}    ${CC_IN_SYNC}
    ...    ignore_case=True
    ...    msg=Switch {{ sw.serial_number }} config-compliance is '${status}', expected '${CC_IN_SYNC}' (pending/out-of-band changes)

{% endfor %}
