  - if:
      properties:
        compatible:
          contains:
            enum:
              - mediatek,mt6880-mmc
              - mediatek,mt6890-mmc
    then:
      properties:
        reg:
          minItems: 2
          maxItems: 2
      anyOf:
        - required: [vmmc-supply]
        - required: [vqmmc-supply]
    else:
      required:
        - vmmc-supply
        - vqmmc-supply

