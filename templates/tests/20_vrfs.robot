{# iterate_list fabric.vrfs name vrf_name #}
*** Settings ***
Documentation    NDFC VXLAN EVPN — VRF intent verification for fabric {{ fabric.name }}
# iterate_list renders this one folder deeper (tests/<vrf>/20_vrfs.robot), so ../../
Resource         ${CURDIR}/../../common/ndfc_session.resource
Suite Setup      Open NDFC Connection

*** Variables ***
${VRFS_PATH}    {{ ndfc.api_base }}{{ ndfc.endpoints.vrfs }}

*** Test Cases ***
{% for vrf in fabric.vrfs | default([]) if vrf.name == vrf_name %}
VRF {{ vrf.name }} Exists On Fabric {{ fabric.name }}
    [Tags]    vrf    intent    {{ fabric.name }}
    ${path}=    Resolve Endpoint    ${VRFS_PATH}    {{ fabric.name }}
    ${json}=    NDFC Get    ${path}
    ${name}=    Json Search String    ${json}    [?vrfName=='{{ vrf.name }}'].vrfName | [0]
    Should Be Equal As Strings    ${name}    {{ vrf.name }}
    ...    msg=VRF {{ vrf.name }} not found on NDFC

VRF {{ vrf.name }} VNI And RD Match Intent
    [Tags]    vrf    intent    {{ fabric.name }}
    ${path}=    Resolve Endpoint    ${VRFS_PATH}    {{ fabric.name }}
    ${json}=    NDFC Get    ${path}
    ${vni}=    Json Search String    ${json}    [?vrfName=='{{ vrf.name }}'].vrfId | [0]
    Should Be Equal As Strings    ${vni}    {{ vrf.vni }}
    ...    msg=VRF {{ vrf.name }} VNI mismatch (intent: {{ vrf.vni }})
    # RD lives inside the JSON-encoded vrfTemplateConfig string field.
    ${cfg_str}=    Json Search String    ${json}    [?vrfName=='{{ vrf.name }}'].vrfTemplateConfig | [0]
    ${cfg}=    Convert String To Json    ${cfg_str}
    ${rd}=    Get Value From Json    ${cfg}    $.routeDistinguisher
    Run Keyword If    ${rd}    Should Be Equal As Strings    ${rd}[0]    {{ vrf.rd }}
    ...    msg=VRF {{ vrf.name }} RD mismatch (intent: {{ vrf.rd }})

{% endfor %}
