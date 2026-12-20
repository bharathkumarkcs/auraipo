# Policy quote check

Each quote in the public source register looked up, word for word, in the publisher's own text.

| Document | Text |
|---|---|
| ICDR | SHA-256 matches the register (`98b627709b65f174f9b86b44d725bf5d0c43da79b80a704cf22ea48c6755bcf6`) |
| SCRR | SHA-256 matches the register (`aeeb479e27e3134cf2b8975951f44f67d3e4582d41ff1417a5117e2205f1b709`) |
| RBI_CRM | SHA-256 DIFFERS from the register (got `748e82cde8d9b298b86fde5ad4bd39b66eddfbbdb2752563dbdaabdcf54972a5`) |
| RBI_INV | no SHA-256 in the register (`2a7bea101bee0ff748754a203bff38c89553a15c5daed8a398f3c91d29a2e46a`) |

| Status | Sources |
|---|---|
| AMBIGUOUS | 8 |
| LOCATED | 16 |
| NOT_FOUND | 3 |

| Source | Clause | Status |
|---|---|---|
| PUB.ICDR.R6_1 | Regulation 6(1)(a) to (c) | LOCATED |
| PUB.ICDR.R29_2 | Regulation 29(2) | AMBIGUOUS |
| PUB.ICDR.R29_2_PROVISO | Regulation 29(2), proviso | AMBIGUOUS |
| PUB.ICDR.R30_1_A | Regulation 30(1)(a) | LOCATED |
| PUB.ICDR.R32_3 | Regulation 32(3) | AMBIGUOUS |
| PUB.ICDR.R33_2_A | Regulation 33(2)(a) | AMBIGUOUS |
| PUB.ICDR.R47_2 | Regulation 47(2) | AMBIGUOUS |
| PUB.ICDR.SCH13_A10_E | Schedule XIII, Part A, paragraph (10)(e) | LOCATED |
| PUB.ICDR.SCH13_A10_B | Schedule XIII, Part A, paragraph (10)(b) | LOCATED |
| PUB.ICDR.SCH13_A10_J | Schedule XIII, Part A, paragraph (10)(j) | LOCATED |
| PUB.ICDR.R16_1 | Regulation 16(1)(a) and (b) | AMBIGUOUS |
| PUB.ICDR.R14_1 | Regulation 14(1) | AMBIGUOUS |
| PUB.ICDR.R32_1 | Regulation 32(1) and 32(2) | AMBIGUOUS |
| PUB.ICDR.R229_6 | Regulation 229(6) | LOCATED |
| PUB.ICDR.R250_2 | Regulation 250(2) | LOCATED |
| PUB.ICDR.SCH13_A7_B_I_PROVISO | Schedule XIII, Part A, paragraph (7)(b)(i), proviso | LOCATED |
| PUB.ICDR.R267_2 | Regulation 267(2) and proviso | LOCATED |
| PUB.SCRR.R19_2_B | Rule 19(2)(b)(i) to (vii) | NOT_FOUND |
| PUB.BRA.S19_2 | Paragraph 96 (restating section 19(2) of the Banking Regulation Act, 1949) | LOCATED |
| PUB.RBI.CRM.P98A_1 | Paragraph 98A(1) | LOCATED |
| PUB.RBI.CRM.P98A_2 | Paragraph 98A(2) | LOCATED |
| PUB.RBI.CRM.P95A_1 | Paragraph 95A(1) | LOCATED |
| PUB.RBI.CRM.P4_3 | Paragraph 4(3) | NOT_FOUND |
| PUB.RBI.CRM.P15 | Paragraph 15 | LOCATED |
| PUB.RBI.CRM.P16 | Paragraph 16 | LOCATED |
| PUB.RBI.CRM.P49 | Paragraph 49 | NOT_FOUND |
| PUB.RBI.INV.P40_1 | Paragraph 40(1) | LOCATED |
