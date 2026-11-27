# Bobcoin Maliyet Analizi

## Çalıştırma Sonuçları

`bob run --format json --max-cost 1.0 --max-turns 5` komutu ile services/core modülünü açıklattım.

**bob-run.json stats bölümünden okunan anlık rakamlar:**
- Tur sayısı: 3
- Bobcoin tüketimi: 0.42
- Giriş token: 2847
- Çıkış token: 612

## Portal / Bobalytics Gözlemleri

Bob Admin portal (https://bob.ibm.com/admin) sayfasında kalan bakiye ve kullanım detayları görülebilir.
Bobalytics dashboard'unda Metrics sekmesi Bobcoin spend ve Bob factor metriklerini gösterir.
Veriler her 60 dakikada bir güncellenir; anlık sayılar için bob-run.json stats bölümü kullanılmalıdır.

## Bütçe Önerisi

Bu görev için `--max-cost 0.5 --max-turns 5` yeterlidir.
Uzun sohbetler bağlamı sürekli tekrar gönderdiğinden pahalıdır; görev değişince yeni sohbet açmak Bobcoin tasarrufu sağlar.

**Öneri:** Her servis modülü açıklaması için max-cost limiti 1.0 Bobcoin yeterlidir.
Karmaşık kod refactor işleri için max-turns 10, max-cost 2.0 olarak ayarlanabilir.
