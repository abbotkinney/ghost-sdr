# Ghost CSS software codec v1

Opaque Chirp Bridge frame bytes
  -> GCS1 binary envelope (big-endian length + CRC-32)
  -> groups of five bytes
  -> four 10-bit SF10 symbols per group
  -> two [up-anchor, data, down-anchor, data] synthetic bursts
  -> complex-IQ sample array

The codec is a deterministic software-only modulation experiment. It does
not implement Semtech LoRa, an SX1262 modem, an RF driver, or an over-the-air
link. It does not claim that generated samples were captured from hardware.

The original Chirp Bridge frame remains opaque to the codec and is recovered
byte-for-byte. The GCS1 envelope is an internal codec container, not a new
Chirp Bridge message kind or an RP13/RP13E wire change.

Limits: one frame per stream; 13–4096 source bytes; clean synthetic bursts;
no multipath, sample-clock drift, arbitrary CFO, noise, or physical channel
model. ghost_css.py remains the lower-level experimental detector.