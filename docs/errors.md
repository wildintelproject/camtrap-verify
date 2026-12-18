# Errors

Every error of the web API is a **problem detail** ([RFC 9457](https://www.rfc-editor.org/rfc/rfc9457)), as
`application/problem+json`, the same as in the other WildINTEL apps:

```json
{
  "type": "https://wildintelproject.github.io/camtrap-verify/latest/errors/#trapper-certificate",
  "title": "The certificate of the Trapper server can't be verified",
  "status": 502,
  "detail": "No se pudo verificar el certificado del servidor…",
  "instance": "/api/trapper/login"
}
```

- `type` is the kind of error: its entry below. An error of no kind of its own is `about:blank`, titled as its status.
- `title` is the same for every error of the kind; `detail` is what happened this time, as the app shows it.
- `status` is the HTTP status. The same kind can come with more than one: the route says which.
- A request that does not match what a route expects has a member of its own, `errors`: the fields that are wrong, each with where it is
  (`loc`) and what is wrong (`msg`). Its `detail` is the same said in one sentence.
- The OpenAPI (`/openapi.json`) says it of every route: a 4XX, a 422 and a 5XX are a problem.

## The kinds

### `backup-refused`

**The file is not a backup that can be put back.** The file is not a ZIP, is not a backup of CamTrap Verify, is of a newer version of the
application, is damaged, or holds a session that can't be restored. Nothing was changed. Choose another file, or update the application.

<small>Raised with the code `backup_refused`.</small>

### `invalid-request`

**The request is not valid.** A field is missing or is not of the kind the route expects. `errors` says which, and where.

<small>Raised by the validation of the request.</small>

### `no-session`

**No session is open.** What was asked needs a session, and none is open. Open one from the welcome page, or set one up.

<small>Raised with the code `no_session`.</small>

### `not-opened-by-the-app`

**The page was not opened by the app.** The app was started with a one-time key and this page does not have it, so the API does not answer
it. Close the page and open the app again, or open the address the app printed when it started.

<small>Raised by `web.access`, with a 401.</small>

### `not-same-origin`

**The request is not of this page.** What changes something is only answered when it comes from the page the app serves, not from another
port of this computer.

<small>Raised by `web.access`, with a 403.</small>

### `server-error`

**The app failed.** Something unforeseen went wrong. The log of the app (Settings → General, in expert mode) says what.

<small>Raised for any error that has no other kind, with a 500.</small>

### `trapper-certificate`

**The certificate of the Trapper server can't be verified.** The server uses a self-signed certificate or one of an unknown authority. If
you trust the server, turn on the self-signed option in the Trapper settings and try again.

<small>Raised with the code `trapper_certificate`.</small>

### `wrong-host`

**The request is not for this computer.** The API only answers the names of this computer (`127.0.0.1`, `localhost`, `[::1]`).

<small>Raised by `web.access`, with a 400.</small>
