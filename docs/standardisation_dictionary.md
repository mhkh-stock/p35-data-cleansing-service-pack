# Standardisation dictionary — Indus Traders (SAMPLE)

Every canonical value the cleaner maps to, and every messy
spelling it accepts. The cleaner reads the machine-readable
version, `data/standardisation_dictionary.csv` — this document
is the human-readable copy of the same table, generated from
the same source, so the two can never disagree.

Rule: a value is canonical when it appears exactly as listed
under **Canonical**. Anything else in the **Accepted variants**
column is rewritten to the canonical value and logged in
`outputs/cleaning_decisions.csv`. A value in none of the lists
is quarantined, never guessed.

## Products

| Canonical | Accepted variants |
|---|---|
| Air Cooler | `AIR COOLER`; `Air  Cooler`; `air cooler` |
| Atta 10kg | `ATTA 10KG`; `Atta  10kg`; `Atta 10 KG`; `atta 10kg` |
| Basmati Rice 5kg | `BASMATI RICE 5KG`; `Basmati  Rice  5kg`; `Basmati Rice 5 KG`; `basmati rice 5kg` |
| Ceiling Fan | `CEILING FAN`; `Ceiling  Fan`; `ceiling fan` |
| Cooking Oil 5L | `COOKING OIL 5L`; `Cooking  Oil  5L`; `Cooking Oil 5 L`; `cooking oil 5l` |
| Curtain Set | `CURTAIN SET`; `Curtain  Set`; `curtain set` |
| Dinner Set 32pc | `DINNER SET 32PC`; `Dinner  Set  32pc`; `Dinner Set 32 PC`; `dinner set 32pc` |
| Face Cream | `FACE CREAM`; `Face  Cream`; `face cream` |
| Formal Shirt | `FORMAL SHIRT`; `Formal  Shirt`; `formal shirt` |
| Ghee 5kg | `GHEE 5KG`; `Ghee  5kg`; `Ghee 5 KG`; `ghee 5kg` |
| Hair Oil | `HAIR OIL`; `Hair  Oil`; `hair oil` |
| Kids Suit | `KIDS SUIT`; `Kids  Suit`; `kids suit` |
| Kurti 2pc | `KURTI 2PC`; `Kurti  2pc`; `Kurti 2 PC`; `kurti 2pc` |
| LED TV 43in | `LED  TV  43in`; `LED TV 43 IN`; `LED TV 43IN`; `led tv 43in` |
| Men Kurta | `MEN KURTA`; `Men  Kurta`; `men kurta` |
| Microwave Oven | `MICROWAVE OVEN`; `Microwave  Oven`; `microwave oven` |
| Non-stick Cookware Set | `NON-STICK COOKWARE SET`; `Non-stick  Cookware  Set`; `non-stick cookware set` |
| Perfume 100ml | `PERFUME 100ML`; `Perfume  100ml`; `Perfume 100 ML`; `perfume 100ml` |
| Pressure Cooker | `PRESSURE COOKER`; `Pressure  Cooker`; `pressure cooker` |
| Shampoo 1L | `SHAMPOO 1L`; `Shampoo  1L`; `Shampoo 1 L`; `shampoo 1l` |
| Smartphone 5G | `SMARTPHONE 5G`; `Smartphone  5G`; `smartphone 5g` |
| Sofa Cover Set | `SOFA COVER SET`; `Sofa  Cover  Set`; `sofa cover set` |
| Sugar 5kg | `SUGAR 5KG`; `Sugar  5kg`; `Sugar 5 KG`; `sugar 5kg` |
| Tea 500g | `TEA 500G`; `Tea  500g`; `Tea 500 G`; `tea 500g` |
| Winter Shawl | `WINTER SHAWL`; `Winter  Shawl`; `winter shawl` |

## Categories

| Canonical | Accepted variants |
|---|---|
| Beauty & Care | `BEAUTY & CARE`; `Beauty & Care `; `Beauty and Care`; `beauty & care` |
| Clothing | `CLOTHING`; `Clothing `; `clothing` |
| Electronics | `ELECTRONICS`; `Electronics `; `electronics` |
| Groceries | `GROCERIES`; `Groceries `; `groceries` |
| Home & Kitchen | `HOME & KITCHEN`; `Home & Kitchen `; `Home and Kitchen`; `home & kitchen` |

## Cities

| Canonical | Accepted variants |
|---|---|
| Faisalabad | `FAISALABAD`; `Faisalabad `; `faisalabad` |
| Karachi | `KARACHI`; `Karachi `; `karachi` |
| Lahore | `LAHORE`; `Lahore `; `lahore` |
| Multan | `MULTAN`; `Multan `; `multan` |
| Rawalpindi | `RAWALPINDI`; `Rawalpindi `; `rawalpindi` |

## What the dictionary does NOT do

- It never invents a value: a missing email stays blank,
  a missing qty/price quarantines the row.
- It never merges two different products: variants are
  spellings of the same product, not near-matches.
- It never changes a number: amounts and quantities are
  parsed, not re-typed — `Rs. 1,500` becomes 1500,
  never a different figure.
