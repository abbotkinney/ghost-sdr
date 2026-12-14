"""Safety gate for Machine CHIRP. No field layout is guessed here."""
class MachineCHIRPSchemaUnavailable(RuntimeError): pass

def parse(payload: bytes, schema=None):
    if schema is None:
        raise MachineCHIRPSchemaUnavailable(
            "authoritative two-byte header schema and golden vectors are required before parsing"
        )
    raise NotImplementedError("schema-specific parser must be generated from the authoritative definition")
