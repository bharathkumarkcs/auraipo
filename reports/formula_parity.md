# Excel and Python Decimal parity

The workbook formula renderer reads expressions from `app.calc.engine.FORMULA_REGISTRY`. The same registry supplies the Python bank-working evaluator. A saved synthetic XLSX was reopened, each tested formula cell was recalculated with Decimal, and the result was compared exactly with the Python Decimal result.

| Formula group | Saved cells checked | Exactly equal |
|---|---:|---:|
| Bank working, FM-40 through FM-76 | 37 | 37 |
| Annex B workbook-renderable, FM-01 through FM-29, FM-31 and FM-36 through FM-38 | 33 | 33 |
| **Distinct formula IDs** | **70** | **70** |

Three additional representative cells were checked in a separate synthetic workbook: 3/3 equal. They repeat formula IDs already counted above.

The six remaining registry entries are not ordinary scalar workbook formulas: FM-30 chooses among available limits; FM-32 and FM-33 aggregate a variable list; FM-34 and FM-35 return dates; FM-39 applies a named unit scale. They require their own output-path checks. This test proves exact parity for the 70 rendered scalar formula IDs under synthetic accepted inputs. It does not claim that every number on a real deal matches a bank working.
