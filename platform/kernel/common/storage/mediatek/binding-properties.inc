  req-vcore:
    $ref: /schemas/types.yaml#/definitions/uint32
    minimum: 1
    maximum: 2147483647
    description:
      Legacy minimum controller core voltage in microvolts. When explicitly
      declared, the native driver holds this regulator request for the host
      lifetime. It must be paired with dvfsrc-vcore-supply. New frequency-scaling
      integrations should use a separately qualified native OPP contract.

  dvfsrc-vcore-supply:
    description: Regulator supplying the explicitly requested controller core voltage.

