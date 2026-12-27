# Sınav kampı

**Türkçe** · [English](README.en.md)

Ders PDF'lerinden çalışmak için, tamamen kendi bilgisayarında çalışan bir uygulama. Notu konu konu anlatıyor, anlamadığını söyleyince cevap veriyor, adım adım çözümlü sınav hazırlıyor ve yanlışlarını saklıyor. Notundan gelen kısmın kenarında bir çizgi ve sayfa numarası var; modelin eklediği kısım "ek açıklama" diye işaretli.

![Notun bir sayfası; konusu açılınca boyalı satırlar dersteki yerlerine gidiyor](docs/images/open-topic.gif)

*Çalışan uygulamadan, örnek notla ve `qwen3.5:9b` modeliyle kaydedildi.*

| Geri döndüğün çalışma masası | Akşam aynı ekran |
|---|---|
| ![Çalışma masası: kaldığın konu, sırada ne var ve nerede zayıfsın](docs/images/desk-830.png) | ![Çalışma masasının koyu görünümü](docs/images/desk-830-dark.png) |

| Sayfanın yanında bir ders | Ardından sorulan bir soru |
|---|---|
| ![Bir ders; imlecin altındaki cümle ve geldiği sayfadaki yer parlıyor](docs/images/lesson.png) | ![Bir örnek daha istenince uygulama kendi sorusunu kurup çözüyor](docs/images/ask.png) |

| Kontrol edilmiş bir sınav sorusu | Telefonda |
|---|---|
| ![Adım adım çözümüyle bir soru](docs/images/exam.png) | ![Aynı ders telefon ekranında](docs/images/lesson-390.png) |

## Neler yapıyor

- **PDF'leri okuyor:** sayfa numaraları, tire ile bölünmüş kelimelerin birleştirilmesi, onarılmış Türkçe harfler ve işaretlenmiş üslerle. Denklem düzenleyicilerin şekil olarak çizdiği büyük parantezleri yerine koyuyor, dosyadan tersten çıkan satırları çeviriyor. Formüllü sayfa resminden de okunuyor, çünkü PDF'in metninde kesirler kayboluyor. Taranmış sayfalar sessizce atlanmıyor, bildiriliyor.
- **Her konuyu anlatıyor:** notun sırasıyla, öğrettiği her fikir ya da yöntem için ayrı bir bölümle. Önce neden gerektiği, sonra ne dediği, her sembolüyle formüller, nasıl kullanıldığı ve adım adım çözülmüş bir örnek. Ardından sık yapılan bir hata ve kendini denemen için, sınav sorularıyla aynı kontrollerden geçmiş bir soru; geçen soru yoksa soru da yok. Dersler PDF açıldıktan sonra arka planda yazılıyor, senin açtığın ders öne geçiyor.
- **Çalışma masanla açılıyor.** Henüz not yokken, PDF'ini alan düğmenin yanında örnek notun bir sayfası derse dönüşüyor, altında da tanıtım akıyor. Sonrasında: hangi derstesin, hangi konuda kaldın (tek düğmeyle geri dönüyorsun), sırada ne var ve hangi konularda hâlâ yanlışın bekliyor. Hepsi gerçekten yaptıklarından geliyor.
- **Her cümlenin kaynağını işaretliyor.** "Notta, s. 7" yalnızca alıntı o sayfada bulunursa ve ikinci bir okuma alıntının bunu söylediğini onaylarsa yazıyor. Cümlenin üstüne gelince sayfadaki o yer parlıyor. Geri kalan her şey ek açıklama diye işaretleniyor.
- **Bir şeyi ters çevirebilecek cümleleri ikinci kez okuyor** (içinde olumsuzluk, "en az", "tersi", "artar", "hafıza" gibi sözler geçenler), ek açıklamalar dahil: yanlış olay ("ikiden azı bozulur" yerine "ikiden azı çalışır"), tersine ya da tümleyenine dönmüş bir değer, o şeyde olmayan bir özellik. Bu okumanın yanlış bulduğu cümle kaldırılıyor. Hesabın her adımının üstündeki cümle yalnızca formülden yazılıyor.
- **Konuşmayı hatırlıyor.** "Anlamadım", "daha ayrıntılı açıkla" ve "bir örnek daha" son cevaba bağlanıyor; "örnek 5" o başlığı ya da bir bölümün içinde onu açan satırı buluyor ve modele sayfalarının tamamını veriyor. Numaralı bir örneği ya da "bu örneği" sorunca önce onu çözüyor, adımları ve sonucu gösteriyor; modelin yarım bıraktığı işlemin sonucunu kod yazıyor. Daha çok ayrıntı istenince her adımın altına neden yapıldığını ve sayıların nereden geldiğini yazıyor, kısa kalan cevabı en az beş cümleye tamamlıyor. Aşağıdaki on üç yöntemden birinde "bir örnek daha"yı model değil kod kuruyor.
- **Üç düzeyde sınav hazırlıyor:** Kolay (hatırlama), Orta ve Zor. Verilen her sorunun çözümü var. İstenenden az soru çıkabiliyorsa kaç tane çıktığını ve nedenini söylüyor. Süreçler tablo olarak veriliyor, çözülmüş bir sıralama zaman şeridi olarak çiziliyor.
- **Hesap sorularını kodla kendisi yazıyor.** On üç standart yöntemde (FCFS, SJF, en kısa kalan süre, öncelikli ve round robin sıralama; Bayes, binom, Poisson, üstel, düzgün, polinom yoğunluk, kesikli dağılım, bağımsız değişkenlerin toplamı) sayıları uygulama seçiyor, cevabı ve her adımı hesaplıyor, yanlış şıkları gerçek hatalardan kuruyor. Bu sorular anında geliyor, model gerektirmiyor (adı geçen bir yöntemden sınav, Ollama kapalıyken bile başlıyor) ve "uygulamanın kendi sorusu" olarak işaretleniyor. Her yöntem birkaç biçimde soruluyor, toplam 111 tür: bitiş süresi, bilinmeyen işlem süresi, sonradan gelen süreç, koşullu olasılık, ortanca, tersten soru. Bir tür art arda iki kez ya da bir sınavda ikiden fazla gelmiyor; aynı bilgiyi soran ikinci bir soru, başka soru kalmayana kadar bekliyor. Bir konu bir yöntemi ancak başlığında ya da metninde adı geçiyorsa alıyor; başka bir konuyu söyleyen başlığı (binomdan söz eden bir normal dağılım) metin bozmuyor. Böyle bir sınavın en çok üçte biri, modelin yazdığı kavram sorularından oluşuyor. Aynı kod dersin altına, notundan olmadığı belirtilen çözülmüş bir örnek koyuyor.
- **Gerisini modele bırakıyor ve bunu söylüyor.** Bu yöntemlerin hiçbiri olmayan bir not, modelin yazdığı soruları alıyor; her birini uygulama hesaplıyor ve ikinci kez okutuyor. Zor düzeyde az soru çıkabiliyor ya da hiç çıkmıyor; uygulama notta hesaplanacak şeyin az olduğunu söylüyor.
- **Aritmetiğe kod karar veriyor.** Model bir hesap yazdığında, belirli integral dahil, yalnızca ifadeyi yazıyor; uygulama onu kendi çözümleyicisiyle hesaplıyor (`eval` yok), formül olarak çiziyor ve yalnız sorudan yapılan ikinci bir çözüm aynı sayıyı vermezse soruyu atıyor. Modelin çoktan seçmeli sorusu ancak ikinci bir okuma, işaretli şıkkı bilmeden ve önce düşünerek, yalnız o şıkkı seçerse kalıyor; metninde hesaplanacak sayılar varsa atılıyor, çünkü o hesabı kontrol eden bir kod yok. Notta yazan bir sonuç hesapla tutmuyorsa çözüm bunu söylüyor.
- **Bir adımdaki sayının nereden geldiğini gösteriyor.** Not o sayıyı örneğin sayfasında ya da bir öncekinde hesapladıysa ("0,2 · 0,7 = 0,14"), o satır adımın altında, sayfasına bağlantıyla duruyor. Bunu kod buluyor ve aritmetiğini kontrol ediyor; modele sorulmuyor.
- **Yanlışlarını** çözümleriyle saklıyor. Listeden yeniden dene; doğru yapınca listeden çıkıyor.
- Gündüz kâğıt, gece koyu görünüm; sen seçene kadar sistemi izliyor. Arayüz Türkçe, İngilizceye çevrilebiliyor. Klavyeyle ve telefonda rahat kullanılıyor.

## Kurulum

[uv](https://docs.astral.sh/uv/) ve [Ollama](https://ollama.com) gerekiyor. Python 3.12 yoksa uv kendisi kurar.

```bash
ollama pull qwen3.5:9b
ollama pull qwen3-embedding:0.6b
```

```bash
git clone https://github.com/seelimsenn/sinav-kampi.git
cd sinav-kampi
uv sync
uv run sinav-kampi
```

Uygulama `http://127.0.0.1:8765` adresinde açılıyor. "Örnek notla dene" örnek belgeyi yüklüyor, yani kendi PDF'in olmadan da deneyebilirsin.

| Ayar | Varsayılan | |
|---|---|---|
| `SINAV_KAMPI_MODEL` | `qwen3.5:9b` | Ollama'da kurulu, resim okuyabilen herhangi bir sohbet modeli; uygulamanın içinden de değiştirilebilir |
| `SINAV_KAMPI_EMBED_MODEL` | `qwen3-embedding:0.6b` | anlama göre arama modeli |
| `SINAV_KAMPI_DATA` | `data` | belgelerinin ve sınavlarının durduğu yer; git'e girmez |
| `SINAV_KAMPI_PORT` | `8765` | `--port` ile de verilebilir |
| `SINAV_KAMPI_OLLAMA_URL` | `http://127.0.0.1:11434` | bu bilgisayarda olmak zorunda |

Anlam araması modeli olmadan da uygulama çalışır, yalnız kelimeyle arar. Belleği az bir bilgisayarda `qwen3.5:4b` daha hızlı, ama hesap sorusu yazmada belirgin biçimde zayıf.

## Sonuçlar

27 Aralık 2026'da, 16 GB bellekli bir dizüstü bilgisayarda `qwen3.5:9b` ile ölçüldü. Kurallar önceden yazıldı: [evaluation/criteria.tr.md](evaluation/criteria.tr.md). Ders, soru-cevap ve sınav sayıları `sample/` içindeki ikinci bir nottan geliyor (sürekli rastgele değişkenler üzerine üç sayfa). Her madde notla karşılaştırılarak bir dil modeli tarafından bir kez okundu, bir insan tarafından kontrol edilmedi (kurallarda "elle" denen yerde yapılan budur).

### Kodun şimdiki hâli

**Not artık görülmemiş sayılmaz:** bir kez ölçüldü (aşağıda) ve çıkanlar okunduktan sonra kod değiştirildi. Dersleri `a5d2e61`, sınavları `a356e5c`, soru-cevapları `ac56f14` commit'i yazdı; aralarında değişen hiçbir şey sınav sorusunun nasıl kurulduğuna dokunmuyor.

| | Sonuç | Hedef |
|---|---|---|
| Hiç yanlışı olmayan dersler, kodun onarımlarından sonra (aşağıda) | 5'te 2 | |
| Sorulan sorular | 3'te 2 | |
| Verilen sınav soruları | 20'de 20 | 10'da en az 9 |
| İşaretli cevabı doğru sınav soruları | 20'de 20 | |
| Hiç kusuru olmayan sınav soruları | 20'de 15 (%75) | en az %85 |
| Orta sınavda kusursuz | 10'da 5: öteki beşi daha önce sorulmuş bilgiyi soruyor | en az %85 |
| Zor sınavda kusursuz | 10'da 10 | en az %85 |

Yirmi sınav sorusunun hepsini kod kurdu; modelin bu sınavlar için yazdığı her soru kontrollerden döndü. Notta az yöntem varken on sorunun hepsi yeni bir şey soramıyor.

Üç sorudan sorulan çözümlü örnek artık her adımıyla, sonucuyla ve her adımın altında bir gerekçeyle geliyor. "Daha ayrıntılı açıkla" hâlâ kalıyor: hesap yeniden basılmak yerine katlanıyor ve ardından altı yeni cümle geliyor, ama bunlar genel kalıyor, çoğunlukla ilk cevabı tekrarlıyor ve biri bozuk.

**Dersler yazıldıktan sonra onarıldı.** [tidy.py](src/sinavkampi/tidy.py) iki tür yanlış cümleyi ve önünde bir şey olmayan bağlaçları çıkarıyor, sınırları yazılmamış integrallere sınır koyuyor, bir tür sembol açıklamasını düzeltiyor ve çıplak bir sayıyı açıklayan tablo satırlarını atıyor. Bu kurallar **aynı notun dersleri okunduktan sonra** yazıldı, yani ona göre ayarlı. Uygulama bunları her derse uyguluyor; burada kayıtlı derslere uygulandılar (`uv run python evaluation/run.py tidy`, `lessons-as-written.json` dosyasının bir kopyasında). Bu beş derste, yoğunluk değerine olasılık diyen bir cümleyi ve varyans formülünün yalnız sürekli değişkenlerde geçerli olduğunu söyleyen bir cümleyi çıkardılar, bir "Bu yüzden"i kaldırdılar, iki integrale sınırlarını verdiler, üstel formüllerdeki `x`'in anlamını düzelttiler ve "1" ile "2" için yazılmış satırları attılar.

`uv run python evaluation/run.py report --results evaluation/results/after-fixes` bu sonuçları her kararın gerekçesiyle yazdırıyor.

### İlk ölçüm, görülmemiş notta

| | Sonuç | Hedef |
|---|---|---|
| Hiç yanlışı olmayan dersler | 5'te 1 | |
| Sorulan sorular | 3'te 1 | |
| Verilen sınav soruları | 20'de 20 | 10'da en az 9 |
| İşaretli cevabı doğru sınav soruları | 20'de 18 | |
| Hiç kusuru olmayan sınav soruları | 20'de 12 (%60) | en az %85 |
| Kodun kurduğu, cevabı doğru sınav soruları | 18'de 18 | |
| Modelin yazdığı, cevabı doğru sınav soruları | 2'de 0 | |

**Hedeflerin çoğu tutmadı.** Uygulama örnek 4 sorulunca başka bir bölümü anlattı; bir ders yoğunluk değerine olasılık dedi; bir dersin altındaki soru başka bir konuya aitti; modelin iki sınav sorusu da yanlıştı; Orta sınavda üç soru daha önce sorulmuş bilgiyi tekrarladı. Bu sonuçlar `evaluation/results/` içinde ve `uv run python evaluation/run.py report` bunları yazdırıyor.

**Süre.** Bir dersin yazılıp kontrol edilmesi 4 ile 8 dakika (uygulama bunları arka planda yazıyor ve cümleleri geldikçe gösteriyor), bir cevap 1,5 ile 3 dakika (en uzunları, birkaç geçişte yazılan ayrıntılı cevaplar), on soruluk bir sınav 2 ile 3 dakika sürdü; kodun kurduğu sorular anında hazır.

**Arama** (ilk örnek not üzerinde 47 soru): doğru sayfa, modele verilen altı parça arasında; kelime ve anlam araması birlikteyken 47 sorunun 45'inde, yalnız anlamla 42'sinde, yalnız kelimeyle 40'ında.

**İki ikinci okuma** ([review_cases.json](evaluation/review_cases.json)): bu etiketli örneklerde 8 yanlış cümlenin 8'ini durdurdu, 10 doğru cümlenin hiçbirini durdurmadı. Yine de neyin geçtiğini yukarıdaki dersler gösteriyor.

## Nasıl çalışıyor

```
PDF ─ harf konumlarıyla sayfalar ─ başlıklardan konular ─ (formüllü sayfalar resimlerinden okunur)
                                              │
          ┌───────────────────────────────────┼──────────────────────────────┐
        ders                          sohbetteki soru                   sınav sorusu
   cümleler + alıntılar        konu başlıkla ya da aramayla       yeni bir durum + çözüm
          │                                    │                             │
   alıntı sayfada mı?                 aynı kontroller,             kod hesaplar, ikinci çözüm
   bunu söylüyor mu?                 yazıldıkça gösterilir          aynı sayıya varmalı

konu bilinen bir yöntemi anıyor ─▶ soru, adımlar ve yanlış şıklar kodla kurulur (model yok)
```

| Dosya | İşi |
|---|---|
| `reading.py`, `repair.py` | PDF'ten temiz metin; her harf sayfadaki yerini hatırlıyor |
| `outline.py`, `route.py` | belgenin konuları ve bir sorunun hangisiyle ilgili olduğu |
| `chunking.py`, `search.py` | parçalar, kelime araması (BM25), anlam araması, ikisinin birleştirilmesi |
| `tutor.py`, `quotes.py`, `tidy.py` | dersler ve cevaplar, her cümlenin kaynağıyla; bilinen hataların onarımı |
| `calc.py`, `solution.py`, `mistakes.py`, `mathtree.py` | aritmetik, adım adım çözümler, yanlış şıklar, MathML olarak formüller |
| `families.py` | kodun kurduğu hesap soruları, her yöntem için bir aile |
| `quiz.py`, `examroom.py`, `grading.py` | sınav yazma, eleme, sınava girme ve puanlama |
| `studio.py` | arka plan sırası: önce dersler, sonra bir soru stoku; sen bir şey sorunca kenara çekiliyor |
| `library.py`, `store.py`, `ollama.py` | belgeler ve geri kalan her şey tek bir SQLite dosyasında; model |
| `server.py`, `web/` | `127.0.0.1` üzerinde FastAPI ve derleme adımı olmayan, elle yazılmış bir arayüz |

**Belgeye güvenilmiyor.** Metni modele, metnin içinden taklit edilemeyen işaretler arasında gidiyor; ekrana da yalnız düz metin ve parça parça kurulan formüller olarak, sıkı bir içerik güvenliği politikası altında geliyor. Sunucu `127.0.0.1` adresini dinliyor ve başka sitelerden gelen istekleri reddediyor.

## Sınırlar

- **Sayfayı okumadan modelin kendi sözlerine güvenme.** Yukarıdaki ölçümde, kodun onarımlarından sonra bile beş dersten yalnız ikisinde hiç yanlış yoktu. Onarımlar yalnız şimdiye kadar görülen hataları biliyor.
- **Kontrollerden geçen bir cümle yine de gevşek yazılmış olabilir.** Çözümlü bir örnek sorulunca cevap "sisli havada gecikme olasılığı"ndan söz etti; oysa not, hem sisli hem gecikmeli olma olasılığını kastediyor.
- **Kaynak satırı sık sık eksik.** Bir adımın altında, kuşku olan her durumda yazılmıyor: tam sayılar; hesabı örnekten önceki sayfadan daha geride kalan bir sayı; notun iki ayrı yoldan bulduğu ya da veri olarak da verdiği bir sayı; örneğin kendisinin hesapladığı ya da önceden söylediklerinden tek işlemle bulabildiği bir sayı. Eşit iki sayı yine de ilgisiz olabilir, bu yüzden satırın gösterdiği sayfaya bak. Hangi örneğin çözüldüğünü uygulamanın anlayamadığı bir derste yalnız notun o konudan önce hesapladıkları sayılıyor.
- **Kontrolleri yapan, kendini okuyan aynı küçük model.** Kod, alıntılanan cümlenin sözlerinin sayfada olduğunu kanıtlıyor; bunların cümleyi destekleyip desteklemediğine ve eklenen açıklamanın doğruluğuna onu yazan model karar veriyor. Bazı yanlış cümleleri kaçırıyor, bazı doğruları da kaldırıyor. Parlayan satırı oku ve yalnız ek açıklamadan öğrenme.
- **Kodun kurduğu sorular yalnız on üç yöntemi kapsıyor:** işletim sistemleri (sıralama) ve olasılık. Hikâyeleri az (beklenen otobüs, bir pompa, bir pil), bu yüzden birkaç sınavdan sonra birbirine benziyorlar. Az yöntemli bir not, aynı bilgiyi evirip çeviren bir sınav çıkarıyor. Yöntem adıyla bulunuyor: adını anmadan öğreten bir slayt hiçbir şey almıyor, yalnız adını anan biri alabiliyor.
- **Hesaplanan bir sayı yanlış soruyu cevaplayabilir** (modelin yazdığı hesaplarda). Aritmetik yapısı gereği doğru; ama sorunun istediği hesabın o olup olmadığı, tek bir modelin iki çözümünün uyuşmasına dayanıyor.
- **Slaytları baştan sona resim olan bir konuya ders** ve soru yazılmıyor; uygulama başlıktan uydurmak yerine bunu söylüyor.
- **Dizüstü bilgisayarda yavaş.** Yukarıdaki sürelere bak. Yeni bir belgenin ilk dersi cümlelerini yazıldıkça, kontrol edilmeden önce gösteriyor; gerisi arka planda hazırlanıyor. Bir sınav yazılırken henüz hazır olmayan ders onu bekliyor.
- **Slaytlardaki formüller modelin resim okumasından geliyor;** model bir sembolü yanlış okuyabilir.
- **Bazı dosyaların içinde yanlış üsler var.** Kimi denklem yazı tipleri küçük harflerine yanlış kod veriyor, "x²" bu yüzden "x(" olarak geliyor. Uygulama bunu düzeltemiyor; dersin, cevabın ve sorunun üstünde o sayfaları adıyla söylüyor ve formülleri sayfayla karşılaştırmanı istiyor.
- **Taranmış sayfalar için yazı tanıma (OCR) yok.** Bildiriliyor ve dışarıda bırakılıyorlar.
- **Tek kullanıcı, tek bilgisayar.** Hesap yok. Bilgisayarında program açabilen herkes `data/` klasörünü okuyabilir.
- **Küçük bir ölçüm.** Yukarıdaki sayılar bu proje için yazılmış iki kısa nottan geliyor; senin PDF'inde aynısını vaat etmiyor.

## Geliştirme

```bash
uv run pytest
uv run ruff check .
```

Testler model gerektirmiyor. Kodun kurduğu her ailenin her türü, 200 rastgele çekilişte ikinci bir yoldan kontrol ediliyor: sayılar sorunun sözlerinden geri okunuyor ve sonuç başka türlü bulunuyor (sıralama birim birim zamanla, binom bütün diziler sayılarak, integraller şeritler toplanarak). `uv run --with playwright pytest tests/test_pages.py` yalnız bir tarayıcının söyleyebileceğini kontrol ediyor; örneğin geniş ekranda hiçbir şeyin kenara değmediğini, telefonda alt satıra kaymadığını (Chrome ister, model istemez). `uv run --with playwright python docs/screenshots.py` bu dosyadaki resimleri çalışan uygulamadan çekiyor (Chrome ve Ollama ister), `uv run python docs/demo.py` ise açılış sayfasındaki örneği yazıyor.

## Nasıl yaptım

Konuyu ben seçtim, uygulamayı kendim denedim. İlk sürümü geri çevirdim: pratik değildi, çalışmaya yetmeyecek kadar kısa anlatıyordu ve soruları fazla kolaydı. Tam anlatımlar ve çok adımlı, daha zor sorular bundan doğdu. Kod, testler ve metinlerde yapay zekâ asistanıyla (Claude) çalıştım.

## Lisanslar

Kod [MIT lisansı](LICENSE) altında.

| Parça | Lisans |
|---|---|
| Örnek ders notu, bu proje için yazıldı | CC BY 4.0 |
| [`qwen3.5:9b` ve `qwen3.5:4b`](https://ollama.com/library/qwen3.5) (depoda yok) | Apache-2.0 |
| [`qwen3-embedding:0.6b`](https://huggingface.co/Qwen/Qwen3-Embedding-0.6B) (depoda yok) | Apache-2.0 |
| [pypdfium2](https://github.com/pypdfium2-team/pypdfium2) ve PDFium | Apache-2.0 / BSD-3-Clause |
| Hanken Grotesk, `web/fonts` içinde | SIL Open Font License 1.1 |
| [latex2mathml](https://github.com/roniemartinez/latex2mathml) | MIT |
