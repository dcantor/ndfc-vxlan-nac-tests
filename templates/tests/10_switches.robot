*** Settings ***
Documentation    NDFC — switch inventory (serial + role) for fabric {{ fabric.name }}
Resource         ${CURDIR}/../common/ndfc_session.resource
Suite Setup      Open NDFC Connection

*** Variables ***
${SWITCHES_PATH}    {{ ndfc.api_base }}{{ ndfc.endpoints.switches }}

*** Test Cases ***
{% for sw in fabric.switches | default([]) %}
Switch {{ sw.hostname }} ({{ sw.serial_number }}) Present With Role {{ sw.role }}
    [Tags]    switch    intent    {{ fabric.name }}
    ${path}=    Resolve Endpoint    ${SWITCHES_PATH}    {{ fabric.name }}
    ${json}=    NDFC Get    ${path}
    ${serial}=    Json Search String    ${json}    [?serialNumber=='{{ sw.serial_number }}'].serialNumber | [0]
    Should Be Equal As Strings    ${serial}    {{ sw.serial_number }}
    ...    msg=Switch {{ sw.serial_number }} not found in fabric {{ fabric.name }}
    ${role}=    Json Search String    ${json}    [?serialNumber=='{{ sw.serial_number }}'].switchRole | [0]
    Should Be Equal As Strings    ${role}    {{ sw.role }}
    ...    ignore_case=True
    ...    msg=Switch {{ sw.serial_number }} role mismatch (intent: {{ sw.role }})

{% endfor %}
