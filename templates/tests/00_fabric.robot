*** Settings ***
Documentation    NDFC — fabric existence + type for {{ fabric.name }}
Resource         ${CURDIR}/../common/ndfc_session.resource
Suite Setup      Open NDFC Connection

*** Variables ***
${FABRIC_PATH}    {{ ndfc.api_base }}{{ ndfc.endpoints.fabric }}

*** Test Cases ***
Fabric {{ fabric.name }} Exists With Correct Type
    [Tags]    fabric    intent
    ${path}=    Resolve Endpoint    ${FABRIC_PATH}    {{ fabric.name }}
    ${json}=    NDFC Get    ${path}
    ${type}=    Get Value From Json    ${json}    $.templateName
    Should Be Equal As Strings    ${type}[0]    {{ fabric.type }}
    ...    msg=Fabric {{ fabric.name }} templateName does not match intent ({{ fabric.type }})
