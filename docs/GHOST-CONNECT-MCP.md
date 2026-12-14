# Ghost Connect MCP — Device Connectivity Contract

**Status:** Architecture contract, draft 1  
**Home:** Ghost-SDR  
**Purpose:** Give an AI client, browser, or local application one small, understandable interface for discovering devices and exchanging messages or objects without exposing the full Venice networking stack.

## 1. Product boundary

Ghost Connect is the simple front door. It is not a new network protocol and it is not a replacement for Ghost-SDR.

- **Ghost Connect MCP:** MCP tools/resources presented to clients.
- **Ghost-SDR core:** peer identity, messaging, routing, replay protection, delivery receipts, and store-and-forward.
- **Transport adapters:** IP/WireGuard, Wi-Fi, Bluetooth, Reticulum, and future radio transports.
- **chirpOS:** radio hardware inventory, driver lifecycle, and local radio adapter management.
- **RTT-Ping:** optional radio-site registry, RF test orchestration, and measured network/RF diagnostics.
- **Chirp Bridge:** its own 13-byte binary frame and packet adapters; it is not silently reinterpreted as Ghost-SDR framing.

The MCP is a control/API surface. It MUST NOT become the packet format carried over radio. Radio and constrained-link data remain binary and transport-bounded.

## 2. User-facing mental model

A user should only need to understand:

1. Find a device.
2. Check what it can do.
3. Connect.
4. Send a message or file.
5. See whether it arrived.

Transport selection, route discovery, retries, object chunking, and delivery receipts are handled behind this interface and reported in plain language.

## 3. MCP tools

The initial server should expose a deliberately small tool set.

| Tool | Purpose | Side effect |
|---|---|---|
| `discover_devices` | Find peers visible through enabled transports | No |
| `inspect_device` | Return identity reference, verified capabilities, and reachability | No |
| `list_transports` | Report enabled adapters and their health | No |
| `connect_device` | Establish an authenticated peer session if required by the selected transport | Yes |
| `disconnect_device` | Close a session without deleting peer identity | Yes |
| `send_message` | Send a bounded text/message object | Yes |
| `send_object` | Send an image/file by object reference or streaming source | Yes |
| `get_delivery_status` | Inspect queued, relayed, delivered, expired, or failed state | No |
| `probe_link` | Request a diagnostic probe through an explicitly enabled diagnostic adapter | Yes; diagnostic only |

MCP tool schemas SHOULD use stable peer IDs and object references, not raw device paths, arbitrary URLs, shell commands, or credentials. Large file bytes SHOULD use a supported resource/streaming path rather than base64 in a tool argument.

### 3.1 Suggested tool inputs

- `discover_devices({ transport_filter?, include_cached? })`
- `inspect_device({ peer_id })`
- `connect_device({ peer_id, transport_id? })`
- `disconnect_device({ peer_id, session_id? })`
- `send_message({ peer_id, text, expiry_ms? })`
- `send_object({ peer_id, object_ref, expiry_ms?, preferred_transport? })`
- `get_delivery_status({ transfer_id })`
- `probe_link({ peer_id, diagnostic_profile })`

These are MCP tool contracts, not wire-message definitions. Exact JSON Schema and SDK implementation are part of the server implementation milestone.

## 4. MCP resources

Read-only resources SHOULD expose:
- `ghost://devices` — current peer inventory and provenance;
- `ghost://devices/{peer_id}` — one peer's verified capabilities and reachability;
- `ghost://transports` — configured transport adapters and health;
- `ghost://transfers/{transfer_id}` — transfer state and receipt summary.

Resources MUST omit credentials, private keys, owner tokens, and private radio-site secrets.

## 5. Device state is not one boolean

Keep these states separate:

- **SEEN:** a beacon or cached record exists.
- **IDENTIFIED:** identity was verified by the configured identity mechanism.
- **REACHABLE:** a route or direct path currently works.
- **CONNECTED:** a session is established where the transport requires one.
- **CAPABLE:** a capability is advertised and verified by the adapter.
- **AUTHORIZED:** policy permits the requested operation.

Discovery MUST NOT imply identity, reachability, or permission. A device can be reachable without being authorized to receive a particular object or perform a privileged action.

## 6. Transport selection

The dispatcher chooses only from transports that are:
1. enabled by the owner;
2. actually initialized;
3. compatible with the peer and operation;
4. within the transport's declared payload and resource limits;
5. permitted by local policy.

The caller MAY request a preferred transport, but the dispatcher MUST report when it cannot use that transport. It MUST NOT silently claim that a radio path was used when the message went over IP.

A route record should identify the actual path, for example `wifi-local`, `bluetooth-spp`, `reticulum-rnode`, or `wireguard-ip`, and include evidence freshness.

## 7. Relationship to RTT-Ping

RTT-Ping remains separate. Ghost Connect may call its documented site registry and agent interfaces through a diagnostic adapter, but it must not absorb or duplicate:
- the RTT-Ping multi-site registry;
- the RF engine;
- SDR site credentials;
- IQ capture sessions;
- RF sample-timeline RTT calculations.

Keep network RTT and RF sample RTT distinct. A normal peer connection must not require an SDR site to exist.

RTT-Ping's registry is metadata-only; radio operation belongs to the authenticated site agent. Ghost Connect MUST NOT accept arbitrary shell commands or arbitrary transmit command strings from MCP callers.

## 8. Object transfer

Messages and files share the peer/receipt model but use different payload paths.

An object manifest SHOULD contain:
- object ID;
- media type;
- total byte length;
- content digest (SHA-256);
- codec/format identifier;
- chunk size and chunk count;
- expiry;
- optional preview/thumbnail reference.

Each chunk is independently bounded by the selected transport's actual maximum payload. The receiver reassembles by object ID and chunk index, validates lengths and final digest, and only then marks the object complete.

For low-rate radio:
- send a short notification or object pointer first;
- prefer a thumbnail or reduced representation;
- queue bounded chunks only when the transport profile permits;
- use expiry, acknowledgements, and retry budgets;
- use Wi-Fi/IP or another higher-capacity route for the full original when available.

A custody/relay receipt is not a final recipient-delivery receipt. The sender retains the object until the configured final-delivery policy is satisfied.

## 9. Security and permission boundaries

- The MCP server MUST use the configured Ghost-SDR identity and policy interfaces.
- Credentials are provisioned outside ordinary tool arguments.
- A discovered transport does not grant transmit permission.
- No arbitrary shell, device-file, raw GPIO, or unrestricted SDR operation tools.
- Radio transmission is a separate privileged operation and is not part of the initial Ghost Connect tool set.
- Every mutating operation has a request ID, expiry/deadline, and auditable outcome.
- If identity or policy services are unavailable, privileged operations fail closed.
- Local diagnostics may be read-only and remain available offline.

## 10. Implementation phases

1. Define language-neutral backend interfaces for peer inventory, session management, message send, object transfer, and delivery status.
2. Implement a mock backend and MCP server contract tests.
3. Implement one real local transport adapter and prove two-device message exchange.
4. Add peer identity and delivery receipts from Ghost-SDR core.
5. Add object chunking/reassembly and resumable transfer.
6. Add optional Reticulum/LXMF adapter.
7. Add optional RTT-Ping diagnostic adapter.
8. Add browser/Android clients against the same backend API.

The repository currently contains architecture scaffolding, not a functioning Ghost-SDR communications core. The MCP server MUST NOT report successful connectivity until the selected backend returns real evidence.

## 11. Acceptance tests

- No devices found: return an empty, valid result without error.
- Cached peer but no current path: show SEEN, not REACHABLE.
- Unknown identity: do not label IDENTIFIED.
- Reachable but unauthorized peer: inspection succeeds; protected send is denied.
- Two simulated peers: message send and receipt complete.
- Interrupted object transfer: resume without duplicating chunks or falsely reporting completion.
- Digest mismatch: reject the assembled object.
- RTT-Ping unavailable: ordinary local/Wi-Fi peer connection still works.
- Radio adapter absent: no radio capability is advertised.
- No configured secrets: no credentials are fabricated and protected operations fail closed.

## 12. Non-goals

Ghost Connect is not a new chat application, a universal radio driver, a new binary protocol, an SDR control console, or a central cloud registry. Its value is that a user does not need to understand those components to connect two authorized devices.
