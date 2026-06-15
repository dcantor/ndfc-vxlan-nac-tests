{# iterate_list fabric.networks name net_name #}
*** Settings ***
Documentation    NDFC VXLAN EVPN — network intent verification for fabric {{ fabric.name }}
# iterate_list renders this one folder deeper (tests/<net>/30_networks.robot), so ../../
Resource         ${CURDIR}/../../common/ndfc_session.resource
Suite Setup      Open NDFC Connection

*** Variables ***
${NETWORKS_PATH}    {{ ndfc.api_base }}{{ ndfc.endpoints.networks }}

*** Test Cases ***
{% for net in fabric.networks | default([]) if net.name == net_name %}
Network {{ net.name }} Exists On Fabric {{ fabric.name }}
    [Tags]    network    intent    {{ fabric.name }}
    ${path}=    Resolve Endpoint    ${NETWORKS_PATH}    {{ fabric.name }}
    ${json}=    NDFC Get    ${path}
    ${name}=    Json Search String    ${json}    [?networkName=='{{ net.name }}'].networkName | [0]
    Should Be Equal As Strings    ${name}    {{ net.name }}
    ...    msg=Network {{ net.name }} not found on NDFC

Network {{ net.name }} L2VNI Matches Intent
    [Tags]    network    intent    {{ fabric.name }}
    ${path}=    Resolve Endpoint    ${NETWORKS_PATH}    {{ fabric.name }}
    ${json}=    NDFC Get    ${path}
    ${l2vni}=    Json Search String    ${json}    [?networkName=='{{ net.name }}'].networkId | [0]
    Should Be Equal As Strings    ${l2vni}    {{ net.l2_vni }}
    ...    msg=Network {{ net.name }} L2VNI mismatch (intent: {{ net.l2_vni }})

Network {{ net.name }} VLAN And Gateway Match Intent
    [Tags]    network    intent    {{ fabric.name }}
    ${path}=    Resolve Endpoint    ${NETWORKS_PATH}    {{ fabric.name }}
    ${json}=    NDFC Get    ${path}
    # VLAN id and gateway live inside the JSON-encoded networkTemplateConfig string.
    ${cfg_str}=    Json Search String    ${json}    [?networkName=='{{ net.name }}'].networkTemplateConfig | [0]
    ${cfg}=    Convert String To Json    ${cfg_str}
    ${vlan}=    Get Value From Json    ${cfg}    $.vlanId
    Should Be Equal As Strings    ${vlan}[0]    {{ net.vlan }}
    ...    msg=Network {{ net.name }} VLAN mismatch (intent: {{ net.vlan }})
    ${gw}=    Get Value From Json    ${cfg}    $.gatewayIpAddress
    Should Be Equal As Strings    ${gw}[0]    {{ net.gateway }}
    ...    msg=Network {{ net.name }} gateway mismatch (intent: {{ net.gateway }})

{% endfor %}
