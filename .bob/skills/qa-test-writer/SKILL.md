---
name: qa-test-writer
description: >-
  Use when writing tests for Aurora Pay services. Activate when asked to
  write or add tests for services/core or services/limits. Kullan when
  coverage arttirilacaksa veya negatif sinir degeri testleri yazilacaksa.
---
# QA Test Yazma Proseduru

Aurora Bank ENGINEERING-HANDBOOK.md bolum 4 standardina gore test yazma adimlari.

## Setup

Her test dosyasinda autouse fixture ile store sifirla:

```python
import pytest
from fastapi.testclient import TestClient
from services.core import store
from services.core.main import app

client = TestClient(app)

@pytest.fixture(autouse=True)
def _reset_store():
    store.reset()
    yield
    store.reset()
```

## Test Yapisi

Her ozellik icin uc test turu zorunludur:

1. **Mutlu yol (happy path)**: Gecerli girdi ile basarili sonuc
2. **Negatif durum**: Gecersiz girdi, hatali durum
3. **Sinir degeri (boundary)**: Tam limite esit deger, minimum/maksimum

## Ornek Test

```python
def test_transfer_at_exact_balance_boundary():
    # Arrange
    client.post("/accounts", json={"id": "A", "owner_name": "Test", "iban": "TR001", "balance": 100.50})
    client.post("/accounts", json={"id": "B", "owner_name": "Test2", "iban": "TR002", "balance": 0})
    # Act
    response = client.post("/transfers", json={"from_account": "A", "to_account": "B", "amount": 100})
    # Assert - 100 + 0.50 ucret = 100.50, tam bakiye
    assert response.status_code == 201
```

## Onemli Kurallar

- TestClient kullan, ic fonksiyonlari direkt import etme
- store.reset() her testten once calistirilmali
- Hata bulunursa testi gevsetme, hatayi raporla
- Decimal hassasiyeti: float karsilastirma yapma, str() ile karsilastir
- Sinir deger testleri: 999.99, 1000.00, 1000.01 icin ucret farkliliklar
