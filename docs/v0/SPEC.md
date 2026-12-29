# Card protocol · standalone excerpt

Adapted from the interface specification, sections 12.1–12.3. Only the four public message formats are reproduced. Angle brackets mark fields, not values.

- `::lumi-record{object="<slug of the object>" id="<uuid of the record>"}`
- `::lumi-request{id="<uuid of the item>"}`
- `[Lumi] Request <id> answered: <answer>`
- `[Lumi] Request <id> dismissed.`
