import unittest
from chirpOS.lab.adapters.morse import decode_runs
from chirpOS.lab.adapters.ax25 import fcs_x25, parse_frame, AX25Error
from chirpOS.lab.adapters.aprs import parse_payload
from chirpOS.lab.adapters.packet import LoRaPacketAdapter
from chirpOS.lab.adapters.external import JS8CALL, M17
from chirpOS.lab.adapters.machine_chirp import parse, MachineCHIRPSchemaUnavailable
from chirpOS.lab.symbols import SymbolTable

class DecoderTests(unittest.TestCase):
    def test_symbol_table_is_unicode_and_language_neutral(self):
        t=SymbolTable("test",{"x":"Ж","y":"あ"})
        self.assertEqual(t.decode(["x","y","?"]),"Жあ�")
        self.assertEqual(t.encode("Жあ"),("x","y"))
    def test_morse_sos_from_runs(self):
        runs=[(1,1),(0,1),(1,1),(0,1),(1,1),(0,3),(1,3),(0,1),(1,3),(0,1),(1,3),(0,3),(1,1),(0,1),(1,1),(0,1),(1,1)]
        self.assertEqual(decode_runs(runs,unit=1)["text"],"SOS")
    def test_aprs_status(self):
        self.assertEqual(parse_payload(">hello")["status"],"hello")
    def test_lora_adapter_preserves_bytes(self):
        a=LoRaPacketAdapter(10); self.assertEqual(a.receive(b"abc").payload,b"abc")
        with self.assertRaises(ValueError): a.receive(b"x"*11)
    def test_external_profiles_never_claim_decode(self):
        self.assertEqual(JS8CALL.prepare(b"abc").status,"NOT_DECODED")
        self.assertEqual(M17.prepare(b"abc").profile_id,"human.m17")
    def test_machine_schema_fails_closed(self):
        with self.assertRaises(MachineCHIRPSchemaUnavailable): parse(b"\x00\x01")
    def test_bad_ax25_fcs_rejected(self):
        with self.assertRaises(AX25Error): parse_frame(b"\x00"*20)
if __name__=="__main__": unittest.main()
