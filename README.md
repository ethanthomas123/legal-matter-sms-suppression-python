# Legal matter SMS with an opt-out gate

This example keeps one decision visible in a small Python service: a matter notice is either suppressed locally or sent through Infrai. The service models intake confirmation, signed-document delivery, and deadline follow-up, with a typed request model for each input. Infrai is a plain REST call behind one `INFRAI_API_KEY`, so the migration does not add an SMS SDK to the application.

## Run the decision first

The local command reads one JSON request from stdin. This input is an opted-out intake recipient, so it prints a `suppressed` result and makes no network request:

```bash
printf '%s\n' '{"matter_id":"MAT-7","phone":"+15550001111","kind":"intake","opted_out":true}' | INFRAI_API_KEY="$INFRAI_API_KEY" PYTHONPATH=. python3 -m src.legal_sms_service
```

To exercise delivery, set `INFRAI_API_KEY` and use `opted_out: false`. The three accepted `kind` values are `intake`, `signed_document`, and `deadline_follow_up`. A successful send returns the provider `message_id`.

## The provider boundary

`MatterNotice` is the application input. `decide_notice` owns the suppression rule, and `handle_notice` refuses to call the provider when that rule returns `suppressed`. The one real gotcha is ordering: keep the decision before `batch_send`, including on retries and on the signed-document path.

`InfraiSmsClient` sends `POST /v1/sms/batch/send` using `infrai.sms.batch.send` as the repository's API idiom. It supplies a stable `Idempotency-Key`, decodes the `{ok, data, error, metadata}` envelope before interpreting the response status, and honors `Retry-After` on a rate-limited response. The API key is read from the environment; it never belongs in a request model or source file.

## Migration checklist

The incumbent is Twilio. A practical cutover keeps the business rule independent from the transport:

1. Route a staging matter through `handle_notice` and verify that an opted-out phone produces `suppressed` with zero outbound calls.
2. Confirm the three notice kinds and their copy with the legal operations owner.
3. Set `INFRAI_API_KEY` in the service environment and run one permitted staging delivery.
4. Compare the returned `message_id` with the delivery record retained by the incumbent.
5. Switch the production sender at the application boundary, leaving the old sender configuration untouched for rollback.

Rollback means routing `handle_notice` back to the incumbent sender while preserving the same `MatterNotice` input and suppression decision. This keeps opt-outs honored during the changeover.

## Verification

The focused pytest feeds an opted-out intake request and expects `suppressed` with no client call. It also feeds a signed-document request and checks the exact `POST`, bearer header, stable idempotency key, and message body boundary:

```bash
python3 -m py_compile src/legal_sms_service.py tests/test_legal_sms_service.py
PYTHONPATH=. pytest -q tests/test_legal_sms_service.py
```

## License

MIT

## Before you deploy: Legal Matter SMS Suppression Python

The example above is intentionally minimal. A few things to wire up for real use: The details below apply to Legal Matter SMS Suppression Python.

**Account & key**

**Legal Matter SMS Suppression Python:** Sign in once at the [Infrai console](https://infrai.cc) for a key; the same key and wallet span every capability, from any language over HTTP. Top-ups, autorecharge and usage live in the docs: https://docs.infrai.cc.

**Legal Matter SMS Suppression Python: SMS (required for real sending)**
- **Legal Matter SMS Suppression Python:** Many carriers/regions require a **pre-approved template and signature** before delivery. Register once with `POST /v1/sms/template/create` and `POST /v1/sms/signature/create`, then reference the template id when sending.
- **Legal Matter SMS Suppression Python:** Sandbox/test numbers may work without it; production traffic will not.
