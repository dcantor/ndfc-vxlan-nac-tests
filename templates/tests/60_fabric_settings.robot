*** Settings ***
Documentation    NDFC — fabric-wide settings match intent for {{ fabric.name }}.
...              Reads the fabric's nvPairs (Easy_Fabric template settings). nvPairs
...              key names are standard for VXLAN EVPN fabrics — adjust if your build differs.
Resource         ${CURDIR}/../common/ndfc_session.resource
Suite Setup      Open NDFC Connection

*** Variables ***
${FABRIC_PATH}    {{ ndfc.api_base }}{{ ndfc.endpoints.fabric }}

*** Test Cases ***
Fabric {{ fabric.name }} BGP ASN Matches Intent
    [Tags]    settings    intent    {{ fabric.name }}
    ${path}=    Resolve Endpoint    ${FABRIC_PATH}    {{ fabric.name }}
    ${json}=    NDFC Get    ${path}
    ${val}=    Json Search String    ${json}    nvPairs.BGP_AS
    Should Be Equal As Strings    ${val}    {{ fabric.asn }}
    ...    msg=Fabric {{ fabric.name }} BGP_AS mismatch (intent: {{ fabric.asn }})

{% if fabric.replication_mode is defined %}
Fabric {{ fabric.name }} Replication Mode Matches Intent
    [Tags]    settings    intent    {{ fabric.name }}
    ${path}=    Resolve Endpoint    ${FABRIC_PATH}    {{ fabric.name }}
    ${json}=    NDFC Get    ${path}
    ${val}=    Json Search String    ${json}    nvPairs.REPLICATION_MODE
    Should Be Equal As Strings    ${val}    {{ fabric.replication_mode }}
    ...    ignore_case=True
    ...    msg=Fabric {{ fabric.name }} REPLICATION_MODE mismatch (intent: {{ fabric.replication_mode }})
{% endif %}

{% if fabric.multicast_group_subnet is defined %}
Fabric {{ fabric.name }} Multicast Group Subnet Matches Intent
    [Tags]    settings    intent    {{ fabric.name }}
    ${path}=    Resolve Endpoint    ${FABRIC_PATH}    {{ fabric.name }}
    ${json}=    NDFC Get    ${path}
    ${val}=    Json Search String    ${json}    nvPairs.MULTICAST_GROUP_SUBNET
    Should Be Equal As Strings    ${val}    {{ fabric.multicast_group_subnet }}
    ...    msg=Fabric {{ fabric.name }} MULTICAST_GROUP_SUBNET mismatch (intent: {{ fabric.multicast_group_subnet }})
{% endif %}

{% if fabric.overlay is defined and fabric.overlay.anycast_gateway_mac is defined %}
Fabric {{ fabric.name }} Anycast Gateway MAC Matches Intent
    [Tags]    settings    intent    {{ fabric.name }}
    ${path}=    Resolve Endpoint    ${FABRIC_PATH}    {{ fabric.name }}
    ${json}=    NDFC Get    ${path}
    ${val}=    Json Search String    ${json}    nvPairs.ANYCAST_GW_MAC
    Should Be Equal As Strings    ${val}    {{ fabric.overlay.anycast_gateway_mac }}
    ...    ignore_case=True
    ...    msg=Fabric {{ fabric.name }} ANYCAST_GW_MAC mismatch (intent: {{ fabric.overlay.anycast_gateway_mac }})
{% endif %}

{% if fabric.underlay is defined and fabric.underlay.mtu is defined %}
Fabric {{ fabric.name }} Fabric MTU Matches Intent
    [Tags]    settings    intent    {{ fabric.name }}
    ${path}=    Resolve Endpoint    ${FABRIC_PATH}    {{ fabric.name }}
    ${json}=    NDFC Get    ${path}
    ${val}=    Json Search String    ${json}    nvPairs.FABRIC_MTU
    Should Be Equal As Strings    ${val}    {{ fabric.underlay.mtu }}
    ...    msg=Fabric {{ fabric.name }} FABRIC_MTU mismatch (intent: {{ fabric.underlay.mtu }})
{% endif %}
