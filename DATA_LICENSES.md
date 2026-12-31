# Data sources

All were fetched on 2026-12-31 with single downloads.

| Data | Use | In this repo |
|---|---|---|
| [JSONPath compliance test suite](https://github.com/jsonpath-standard/jsonpath-compliance-test-suite), `cts.json` | Tests | Yes, `tests/suite/`, unchanged, with its licence |
| [RFC 9535](https://www.rfc-editor.org/rfc/rfc9535.txt) | The rules, read while writing | No |
| [NIST SP 800-53 catalogue in OSCAL](https://github.com/usnistgov/oscal-content) | Planted mistakes, test | No |
| [CycloneDX example for Juice Shop 11.1.2](https://github.com/CycloneDX/bom-examples/blob/master/SBOM/juice-shop/v11.1.2/bom.json) | Planted mistakes, test | No |
| [Natural Earth populated places, 1:110m](https://github.com/nvkelso/natural-earth-vector/blob/master/geojson/ne_110m_populated_places_simple.geojson) | Planted mistakes, test | No |
| [OpenAPI example "petstore-expanded"](https://github.com/OAI/learn.openapis.org/blob/main/examples/v3.0/petstore-expanded.json) | Planted mistakes, test | No |
| openFDA counts, [CLDR plural rules](https://github.com/unicode-org/cldr-json), [i18next package.json](https://github.com/i18next/i18next/blob/master/package.json) | Planted mistakes, while building | No |

## Licences, quoted

- Test suite, file `LICENSE`: "The BSD-2 license (the "License") set forth below applies to all parts of the jsonpath-compliance-test-suite project."
- CycloneDX examples, file `LICENSE`: "CC0 1.0 Universal"
- Natural Earth, file `LICENSE.md`: "All versions of Natural Earth raster + vector map data found on this website are in the public domain."
- OpenAPI examples, file `LICENSE`: "Attribution 4.0 International"
- CLDR, Unicode License V3: "Permission is hereby granted, free of charge, to any person obtaining a copy of data files"
- NIST OSCAL content, file `LICENSE.md`: "we waive copyright and related rights in the work worldwide through the CC0 1.0 Universal public domain dedication"
- openFDA, https://open.fda.gov/license/: "public domain and made available with a Creative Commons CC0 1.0 Universal dedication"
- i18next: only its small `package.json` was used, for trying things out. The file itself says `"license": "MIT"`.

Only scores from these documents are in the repo, in `src/pathwhy/data/results.json`.

The order in the demo (`src/pathwhy/data/order.json`) is made up.
