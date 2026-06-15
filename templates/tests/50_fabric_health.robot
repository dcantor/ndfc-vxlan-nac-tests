*** Settings ***
Documentation    NDFC — fabric health: switch reachability/oper-status + no critical alarms
...              for fabric {{ fabric.name }}. Field/endpoint names come from
...              data/00-defaults.yaml (ndfc.health / ndfc.alarms_*) — adjust per NDFC version.
Resource         ${CURDIR}/../common/ndfc_session.resource
Suite Setup      Open NDFC Connection

*** Variables ***
${SWITCHES_PATH}    {{ ndfc.api_base }}{{ ndfc.endpoints.switches }}
${STATUS_FIELD}     {{ ndfc.health.switch_status_field }}
${STATUS_OK}        {{ ndfc.health.switch_status_ok }}
${ALARMS_PATH}      {{ ndfc.alarms_path }}

*** Test Cases ***
{% for sw in fabric.switches | default([]) %}
Switch {{ sw.hostname }} ({{ sw.serial_number }}) Is Reachable/Healthy
    [Documentation]    NDFC reports the switch operationally healthy/reachable.
    [Tags]    health    intent    {{ fabric.name }}
    ${path}=    Resolve Endpoint    ${SWITCHES_PATH}    {{ fabric.name }}
    ${json}=    NDFC Get    ${path}
    ${status}=    Json Search String    ${json}    [?serialNumber=='{{ sw.serial_number }}'].${STATUS_FIELD} | [0]
    Should Be Equal As Strings    ${status}    ${STATUS_OK}
    ...    ignore_case=True
    ...    msg=Switch {{ sw.serial_number }} ${STATUS_FIELD}='${status}', expected '${STATUS_OK}'

{% endfor %}
Fabric {{ fabric.name }} Has No Critical Alarms
    [Documentation]    No alarm with a severity in {{ ndfc.alarms_critical_severities | join(', ') }}.
    ...                Adjust ndfc.alarms_path / ndfc.alarms_critical_severities for your version.
    [Tags]    alarms    intent    {{ fabric.name }}
    ${json}=    NDFC Get    ${ALARMS_PATH}
    ${critical}=    Json Search    ${json}    [?{% for s in ndfc.alarms_critical_severities %}{{ ndfc.alarms_severity_field }}=='{{ s }}'{% if not loop.last %} || {% endif %}{% endfor %}]
    Length Should Be    ${critical}    0
    ...    msg=Fabric {{ fabric.name }} has critical/major alarms: ${critical}
