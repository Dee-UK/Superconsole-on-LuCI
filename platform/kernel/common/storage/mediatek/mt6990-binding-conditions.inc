  - if:
      properties:
        compatible:
          contains:
            const: mediatek,mt6990-mmc
    then:
      properties:
        reg:
          minItems: 2
          maxItems: 2

