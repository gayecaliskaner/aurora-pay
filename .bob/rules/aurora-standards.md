# Aurora Bank - Payments Ekibi Kod Standartlari

## Para
- Para tutarlari kod icinde `Decimal` kullanilir. `float` ile para hesabi yapilmaz.
- Yuvarlama ROUND_HALF_UP, 2 ondalik (kurus).

## Hata Yonetimi
- Tum hatalar tek bir hata zarfi ile doner: `{"error": {"code": "...", "message": "..."}}`
- Zarf icindeki `code` alani makine tarafindan okunabilir hata kodu icerir.
- FastAPI varsayilan `{"detail": ...}` govdesi KULLANILMAZ.

## Loglama
- Kisisel veri (PII) loglanmaz: ad-soyad, IBAN, TCKN, telefon, e-posta.
- Log satirlarinda yalnizca teknik kimlikler kullanilir: account_id, transfer_id.
- `logging` modulu kullanilir, `print` kullanilmaz.

## Guvenlik
- Gizli bilgiler (API anahtari, parola, JWT sirri) kodda veya repoda bulunmaz.
- SQL her zaman parametreli sorgu ile calisir; kullanici girdisi SQL'e birlestirilmez.
- Kullanici girdisiyle kabuk komutu calistirilmaz.

## Test
- TestClient ile API seviyesinde test yazilir.
- store.reset() her testten once calistirilir.
- Her ozellik icin mutlu yol + negatif durum + sinir degeri testi zorunludur.
