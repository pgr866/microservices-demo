# What a form may say

*[Español](README.es.md)*

Checks what the user sends before calling any service. What isn't valid gets a 422.

| File | What it is |
|---|---|
| [`validator.go`](validator.go) | The rules of the three forms: adding to the cart, buying and changing the currency |
| [`validator_test.go`](validator_test.go) | Its tests |
