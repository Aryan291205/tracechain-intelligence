class TraceChainError(Exception):
    def __init__(self, message: str, status_code: int = 400, code: str = "tracechain_error"):
        self.message = message
        self.status_code = status_code
        self.code = code
        super().__init__(message)


class BlockchainProviderError(TraceChainError):
    def __init__(self, message: str, status_code: int = 502, code: str = "provider_unavailable"):
        super().__init__(message, status_code=status_code, code=code)


class EvidenceIntegrityError(TraceChainError):
    def __init__(self, message: str):
        super().__init__(message, status_code=409, code="evidence_integrity_error")
