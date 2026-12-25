// Sample lecture note written for this project. Build with: uv run python sample/build.py
//
// Formulas are written in backticks and set on one line in the text face. Stacked
// fractions and Unicode math letters come out scrambled when a PDF reader extracts text.

#let accent = rgb("#1f5a57")
#let muted = rgb("#5c6362")
#let hairline = 0.5pt + rgb("#b9c2c0")

#set document(
  title: "Olasılığın Temelleri",
  author: "Sınav kampı",
  description: "Kesikli olasılığa giriş için özgün ders notu. CC BY 4.0.",
  date: datetime(year: 2026, month: 12, day: 25),
)
#set page(
  paper: "a4",
  margin: (x: 31mm, top: 24mm, bottom: 23mm),
  footer: context align(center, text(size: 9.5pt, fill: muted, counter(page).display())),
)
#set text(
  font: "Libertinus Serif",
  size: 11.5pt,
  lang: "tr",
  hyphenate: false,
  ligatures: false,
  fallback: false,
)
#set par(leading: 0.68em, spacing: 1.2em, justify: false)
#set smartquote(enabled: false)
#set enum(indent: 0.4em, body-indent: 0.7em, spacing: 1em)
#set list(indent: 0.4em, body-indent: 0.7em, spacing: 0.85em, marker: text(fill: accent)[•])

#set heading(numbering: "1")
#show heading.where(level: 2): set heading(numbering: none)
#show heading.where(level: 1): it => block(above: 2.1em, below: 1em, sticky: true, {
  set text(size: 15.5pt, weight: 600)
  text(fill: accent, counter(heading).display())
  h(0.6em)
  it.body
})
#show heading.where(level: 2): it => block(above: 1.55em, below: 0.8em, sticky: true, {
  set text(size: 12pt, weight: 600)
  it.body
})

// Single letters are variables (italic); longer names and words stay upright. Lines may
// break before = or ≈, and before + or − in long sums, but never inside parentheses.
#let formula(source) = {
  show regex("[A-Za-zμσ]+"): it => if it.text.clusters().len() == 1 { emph(it) + h(0.045em) } else { it }
  let split-before(signs, text) = {
    let (pieces, depth) = (("",), 0)
    for word in text.split(" ") {
      if depth == 0 and word in signs { pieces.push(word) } else {
        pieces.last() += if pieces.last() == "" { word } else { " " + word }
      }
      depth += word.matches(regex("[({]")).len() - word.matches(regex("[)}]")).len()
    }
    pieces
  }
  let pieces = split-before(("=", "≈"), source)
  pieces = pieces.map(piece => if piece.clusters().len() > 30 { split-before(("+", "−"), piece) } else { piece })
  pieces.flatten().map(box).join(" ")
}
// The default raw style shrinks text to 0.8em; 1.25em undoes it.
#show raw: set text(font: "Libertinus Serif", size: 1.25em)
#show raw.where(block: false): it => formula(it.text)
#show raw.where(block: true): it => block(inset: (left: 2em), above: 1.1em, below: 1.2em, formula(it.text))

// Definitions, rules and examples stay on one page, so a quote never runs over a page break.
#let tanim(term, body) = block(above: 1.35em, below: 1.35em, breakable: false, {
  text(weight: 600, fill: accent)[Tanım (#term).]
  [ ]
  body
})
#let ornek(number, title, body) = block(above: 1.4em, below: 1.4em, inset: (left: 1.6em), breakable: false, {
  text(weight: 600)[Örnek #number (#title).]
  [ ]
  body
})
#let kural(title, body) = block(above: 1.2em, below: 1.2em, breakable: false, {
  text(weight: 600)[#title.]
  [ ]
  body
})

#set figure(gap: 1em)
#show figure: set block(above: 1.7em, below: 1.7em)
#show figure.where(kind: table): set figure.caption(position: top)
#show figure.caption: it => text(size: 10pt, fill: muted, {
  [#it.supplement #context it.counter.display(). ]
  it.body
})
#set table(stroke: none, inset: (x: 0.9em, y: 0.5em))
#let rule = table.hline(stroke: hairline)

// ---------------------------------------------------------------------------
// Figures
// ---------------------------------------------------------------------------

#let at(x, y, body) = place(top + left, dx: x * 1mm - 20mm, dy: y * 1mm - 5mm, box(
  width: 40mm,
  height: 10mm,
  align(center + horizon, body),
))

#let venn = box(width: 118mm, height: 53mm, stroke: 0.7pt + muted, {
  set text(size: 11pt)
  place(top + left, dx: 14mm, dy: 7mm, ellipse(
    width: 52mm, height: 38mm, stroke: 1pt + accent, fill: accent.transparentize(90%),
  ))
  place(top + left, dx: 45mm, dy: 7mm, ellipse(
    width: 52mm, height: 38mm, stroke: 1pt + accent, fill: accent.transparentize(90%),
  ))
  at(5, 5.5, emph[S])
  at(20, 9, text(fill: accent, weight: 600, emph[A]))
  at(91, 9, text(fill: accent, weight: 600, emph[B]))
  for (label, x, y) in (
    (1, 27, 19), (2, 35, 26), (3, 26, 33), (4, 55.5, 20), (5, 55.5, 32), (6, 77, 20), (7, 81, 31),
    (8, 9, 44), (9, 33, 48.5), (10, 55.5, 48.5), (11, 78, 48.5), (12, 106, 42),
  ) { at(x, y, str(label)) }
})

#let tree = box(width: 142mm, height: 60mm, {
  set text(size: 10.5pt)
  let branch(x1, y1, x2, y2) = place(top + left, line(
    start: (x1 * 1mm, y1 * 1mm), end: (x2 * 1mm, y2 * 1mm), stroke: 0.8pt + accent,
  ))
  let weight(x, y, body) = at(x, y, box(fill: white, inset: (x: 2pt, y: 1.5pt), text(fill: accent, body)))
  place(top + left, dx: 3mm, dy: 29mm, circle(radius: 1mm, fill: accent))
  let stages = (
    (14.5, [0,2], [sisli], (
      (6, [0,7], [gecikmeli], [0,2 · 0,7 = 0,14]),
      (23, [0,3], [zamanında], [0,2 · 0,3 = 0,06]),
    )),
    (45.5, [0,8], [sissiz], (
      (37, [0,1], [gecikmeli], [0,8 · 0,1 = 0,08]),
      (54, [0,9], [zamanında], [0,8 · 0,9 = 0,72]),
    )),
  )
  for (y, share, name, leaves) in stages {
    branch(4, 30, 41, y)
    weight(22.5, (30 + y) / 2, share)
    at(47, y, name)
    for (leaf-y, leaf-share, leaf-name, path) in leaves {
      branch(53, y, 86, leaf-y)
      weight(69.5, (y + leaf-y) / 2, leaf-share)
      at(97, leaf-y, leaf-name)
      at(126, leaf-y, path)
    }
  }
})

#let bars = box(width: 96mm, height: 57mm, {
  set text(size: 10.5pt)
  place(top + left, line(start: (0mm, 46mm), end: (96mm, 46mm), stroke: 0.7pt + muted))
  for (k, share) in (0.10, 0.25, 0.35, 0.20, 0.10).enumerate() {
    let x = 12 + 18 * k
    let height = share * 110
    place(top + left, dx: (x - 6) * 1mm, dy: (46 - height) * 1mm, rect(
      width: 12mm, height: height * 1mm, fill: accent.transparentize(25%),
    ))
    at(x, 46 - height - 3, ([0,10], [0,25], [0,35], [0,20], [0,10]).at(k))
  }
  for k in range(5) { at(12 + 18 * k, 49.5, str(k)) }
  at(48, 55, text(fill: muted)[günlük çay sayısı])
})

// ---------------------------------------------------------------------------
// Text
// ---------------------------------------------------------------------------

#block(below: 1.6em, {
  set par(spacing: 0pt)
  text(size: 25pt, weight: 600)[Olasılığın Temelleri]
  v(5mm)
  text(size: 12pt, fill: muted)[Kesikli olasılığa giriş için ders notu]
  v(4mm)
  line(length: 100%, stroke: 0.8pt + accent)
})

Bu not, olasılık dersinin temel kavramlarını kısa tanımlar ve çözülmüş örneklerle toplar.
Örnekler birkaç tanıdık yerde geçer: bir vapur iskelesi, bir kampüs kütüphanesi, bir çay ocağı,
bir fırın ve bir halı saha. Bölümler birbirinin üzerine kurulur, bu yüzden sırayla okumak en
kolayıdır. Son bölümde çözümü verilmemiş alıştırmalar vardır.

Olayları büyük harflerle, olasılığı `P` harfiyle gösteriyoruz. Ondalık sayılarda virgül, yaklaşık
değerlerde ≈ işareti kullanıyoruz.

= Rastgele deney ve örnek uzay

Sabah iskeleye inen biri, ilk vapurun zamanında mı kalkacağını yoksa gecikeceğini mi önceden
bilemez. Yine de iki ihtimal olduğunu bilir. Olasılık bu tür durumlarla ilgilenir: Tek bir sonucu
kestiremeyiz, ama bütün sonuçların listesini yazabilir ve her birine ne kadar pay düştüğünü
tartışabiliriz.

#tanim[rastgele deney][Aynı koşullarda tekrarlanabilen, olası sonuçlarının tamamı bilinen, ama her
tekrarda hangi sonucun çıkacağı önceden bilinmeyen sürece rastgele deney denir.]

#tanim[örnek uzay][Bir rastgele deneyin bütün olası sonuçlarından oluşan kümeye örnek uzay denir.
Bu notta örnek uzay `S` ile gösterilir; her öğesi bir sonuçtur.]

İyi kurulmuş bir örnek uzay iki şartı sağlar. Birincisi, sonuçlar birbirini dışlar: Deney bir kez
yapıldığında iki sonuç birden çıkamaz. İkincisi, liste eksiksizdir: Deney ne verirse versin, çıkan
şey listede vardır.

#ornek(1)[iki sefer][İskele görevlisi sabahın ilk iki seferini izliyor ve her sefer için zamanında
(Z) ya da gecikmeli (G) yazıyor. Örnek uzay `S = {ZZ, ZG, GZ, GG}` olur ve 4 sonuç içerir. ZG ile GZ
farklı sonuçlardır: Birincisinde ikinci sefer, ikincisinde ilk sefer gecikmiştir.]

Aynı deney için birden fazla örnek uzay kurulabilir; hangisinin uygun olduğu, neyi kaydettiğimize
bağlıdır. Görevli yalnızca geciken sefer sayısını yazsaydı örnek uzay `{0, 1, 2}` olur ve 3 sonuç
içerirdi. Bu liste daha kısadır ama bilgi kaybeder: 1 yazıldığını gördüğümüzde hangi seferin
geciktiğini artık bilemeyiz.

== Örnek uzayın büyüklüğü

Sonlu bir örnek uzayda sonuçlar sayılıp bitirilebilir; iki sefer örneği böyledir. Sayılabilir sonsuz
bir örnek uzayda sonuçlar sıraya dizilebilir ama liste bitmez. Kütüphanede boş masa bulana kadar
kaç kez uğradığımızı sayarsak sonuç `{1, 2, 3, …}` kümesinden bir sayıdır ve bu küme sayılabilir
sonsuzdur. Sayılamaz bir örnek uzayda ise sonuçlar bir aralığı doldurur; fırından çıkan bir ekmeğin
gram cinsinden tam ağırlığı buna örnektir.

Sonlu ve sayılabilir sonsuz örnek uzaylara kesikli örnek uzay denir. Bu not yalnızca kesikli
örnek uzaylarla ilgilenir.

= Olaylar ve küme işlemleri

Çoğu zaman tek bir sonuçla değil, bir özelliği taşıyan sonuçların tamamıyla ilgileniriz. “En az bir
sefer gecikti” demek, sonucun `{ZG, GZ, GG}` kümesinde olduğunu söylemektir.

#tanim[olay][Kesikli bir örnek uzayın her alt kümesine olay denir. Deneyde çıkan sonuç `A` kümesinin
içindeyse `A` olayı gerçekleşti deriz.]

Tek bir sonuçtan oluşan olaya basit olay denir. `S` kümesinin kendisi kesin olaydır, çünkü her
denemede gerçekleşir. Boş küme ∅ ise imkânsız olaydır; hiçbir denemede gerçekleşmez. Sonuç sayısı `n`
olan bir örnek uzayın olay sayısı 2’nin `n`’inci kuvvetidir: `2ⁿ`. İki sefer örneğindeki 4 sonuçtan
`2 · 2 · 2 · 2 = 16` farklı olay çıkar.

Olaylar küme oldukları için onları küme işlemleriyle birleştiririz:

- Birleşim: `A ∪ B` olayı, `A` ile `B` olaylarından en az biri gerçekleştiğinde gerçekleşir.
- Kesişim: `A ∩ B` olayı, `A` ile `B` birlikte gerçekleştiğinde gerçekleşir.
- Tümleyen: `A′` olayı, `A` gerçekleşmediğinde gerçekleşir.
- Fark: `A \ B` olayı, `A` gerçekleşip `B` gerçekleşmediğinde gerçekleşir.

#tanim[ayrık olaylar][Ortak sonucu olmayan, yani `A ∩ B = ∅` koşulunu sağlayan iki olaya ayrık
olaylar denir. Ayrık iki olay aynı denemede birlikte gerçekleşemez.]

#ornek(2)[halı saha seansları][Bir halı sahada günde birer saatlik 12 seans vardır ve seanslar 1’den
12’ye kadar numaralanmıştır. Bu seanslardan biri rastgele seçiliyor. `A`, öğrenci indirimi uygulanan
seanslar olsun: `A = {1, 2, 3, 4, 5}`. `B`, okul takımlarına öncelik verilen seanslar olsun:
`B = {4, 5, 6, 7}`. Bu durumda `A ∩ B = {4, 5}`, `A ∪ B = {1, 2, 3, 4, 5, 6, 7}` ve
`A \ B = {1, 2, 3}` olur. `A′` olayı ise 6’dan 12’ye kadar olan 7 seanstan oluşur.]

#figure(venn, caption: [Halı saha örneğinin örnek uzayı. Ortak bölgede 4 ve 5 numaralı seanslar
vardır.])

Şekil 1’de iki eğrinin de dışında kalan 8, 9, 10, 11 ve 12 numaralı seanslar `(A ∪ B)′` olayını
oluşturur. Bu seanslarda ne indirim ne de öncelik vardır.

== De Morgan kuralları

Tümleyen alınırken birleşim kesişime, kesişim birleşime dönüşür:

```
(A ∪ B)′ = A′ ∩ B′     ve     (A ∩ B)′ = A′ ∪ B′
```

Sözle söylersek, “en az biri gerçekleşti” cümlesinin değili “hiçbiri gerçekleşmedi”, “ikisi de
gerçekleşti” cümlesinin değili “en az biri gerçekleşmedi” olur. Bu iki kural, “en az bir” içeren
soruları kolay olan tarafa çevirmek için sık sık kullanılır.

= Olasılık aksiyomları ve sonuçları

Olasılık, her olaya bir sayı veren bir fonksiyondur. Sayıları nereden bulursak bulalım (gözlemden,
simetriden ya da varsayımdan) üç kurala uymaları gerekir. Bu kurallara olasılık aksiyomları denir;
bu bölümdeki bütün özellikler onlardan türetilir.

+ Hiçbir olayın olasılığı negatif değildir: Her `A` olayı için `P(A) ≥ 0`.
+ Örnek uzayın olasılığı 1’dir: `P(S) = 1`.
+ Ayrık olayların birleşiminin olasılığı, olasılıklarının toplamıdır: `A` ile `B` ayrıksa
  `P(A ∪ B) = P(A) + P(B)`. Bu kural, ikişer ikişer ayrık olan sayılabilir sonsuz çoklukta olay
  için de geçerlidir.

== Aksiyomlardan çıkan kurallar

#kural[Tümleyen kuralı][`A` ile `A′` ayrıktır ve birleşimleri `S` kümesidir. Bu yüzden olasılıklarının
toplamı 1’dir ve `P(A′) = 1 − P(A)` olur. Özel olarak imkânsız olayın olasılığı 0’dır.]

#kural[Sıralama kuralı][`A` olayının bütün sonuçları `B` olayının da içindeyse `P(A) ≤ P(B)` olur. Her
olay `S` kümesinin içinde olduğundan hiçbir olayın olasılığı 1’den büyük olamaz.]

#kural[Birleşim kuralı][Ayrık olsun ya da olmasın, herhangi iki olay için
`P(A ∪ B) = P(A) + P(B) − P(A ∩ B)` eşitliği geçerlidir. Kesişimdeki sonuçlar hem `P(A)` hem de `P(B)`
içinde sayılır; iki kez sayılan bu kısım bir kez çıkarılır.]

#ornek(3)[kütüphanede bir akşam][Kütüphanede 80 öğrenci çalışıyor. Bunların 44’ü dizüstü bilgisayar,
30’u basılı kitap, 14’ü ikisini birden kullanıyor. Rastgele seçilen bir öğrencinin bunlardan en az
birini kullanma olasılığı `(44 + 30 − 14) / 80 = 60/80 = 0,75` olur. Hiçbirini kullanmama olasılığı
tümleyen kuralıyla `1 − 0,75 = 0,25` bulunur. Yalnızca dizüstü bilgisayar kullananlar
`44 − 14 = 30` kişidir ve bu olayın olasılığı `30/80 = 0,375` olur.]

== Eşit olasılıklı sonuçlar

Sonlu bir örnek uzayda bütün sonuçlar eşit olasılıklıysa, bir olayın olasılığı o olaydaki sonuç
sayısının toplam sonuç sayısına bölümüdür. Halı saha örneğinde seans rastgele seçildiği için
`P(A) = 5/12`, `P(B) = 4/12` ve `P(A ∩ B) = 2/12` olur. Birleşim kuralı
`P(A ∪ B) = 5/12 + 4/12 − 2/12 = 7/12` sonucunu verir; Şekil 1’de eğrilerin içindeki 7 seansı saymak
da aynı sonuca götürür.

#ornek(4)[fırın tezgâhı][Sonuçların eşit olasılıklı olması şart değildir. Bir fırına giren müşteri en
fazla bir ürün alıyor: 0,45 olasılıkla simit, 0,30 olasılıkla poğaça, 0,15 olasılıkla açma; 0,10
olasılıkla da hiçbir şey almadan çıkıyor. Bu dört sayının hiçbiri negatif değildir ve toplamları
1’dir, yani aksiyomlara uyarlar. Müşterinin simit ya da açma alma olasılığı `0,45 + 0,15 = 0,60`,
bir ürün alma olasılığı ise `1 − 0,10 = 0,90` olur.]

= Sayma

Sonuçlar eşit olasılıklıysa olasılık hesabı iki sayma işine iner: istenen sonuçların sayısı ve bütün
sonuçların sayısı. Liste yazılamayacak kadar uzunsa sayma kuralları kullanılır.

#kural[Çarpma kuralı][Bir seçim art arda iki adımdan oluşsun. İlk adım `m`, bunların her biri için
ikinci adım `n` farklı biçimde yapılabiliyorsa seçimin tamamı `m · n` farklı biçimde yapılabilir.
Çay ocağında 3 çay türü, 2 bardak boyu ve 4 şeker seçeneğiyle `3 · 2 · 4 = 24` farklı sipariş
oluşur.]

Seçenekler art arda değil de birbirinin yerine sunuluyorsa sayılar toplanır. Menüdeki 5 sıcak ve 3
soğuk içecekten yalnızca biri `5 + 3 = 8` farklı biçimde seçilir.

== Sıralı seçim: permütasyon

1’den `n`’ye kadar olan tam sayıların çarpımına `n` faktöriyel denir ve `n!` ile yazılır; `0! = 1`
kabul edilir. Birbirinden farklı `n` nesne bir sıraya `n!` farklı biçimde dizilir. Kütüphane
bankosunda bekleyen 6 öğrenci için `6! = 720` farklı sıra vardır.

#tanim[permütasyon][Birbirinden farklı `n` nesneden seçilen `k` nesnenin sıraya konmuş her dizilişine
permütasyon denir. Dizilişlerin sayısı, `n` ile başlayıp birer azalan `k` çarpanın çarpımıdır ve
`n! / (n − k)!` değerine eşittir.]

#ornek(5)[turnuva][Halı sahadaki turnuvaya 9 takım katılıyor. Birinci, ikinci ve üçüncü takım
`9 · 8 · 7 = 504` farklı biçimde belirlenebilir. Burada sıra önemlidir: Aynı üç takımın farklı sırayla
dereceye girmesi farklı bir sonuçtur.]

== Sırasız seçim: kombinasyon

#tanim[kombinasyon][Birbirinden farklı `n` nesneden, sıraya bakılmadan seçilen `k` öğeli her alt
kümeye kombinasyon denir. Kombinasyonların sayısı `C(n, k)` ile gösterilir ve
`C(n, k) = n! / (k! · (n − k)!)` formülüyle bulunur.]

Her kombinasyon `k!` farklı sıraya konabildiği için permütasyon sayısı, kombinasyon sayısının `k!`
katıdır. Turnuvadaki 9 takımdan 3’ü kura kurulunda görev alacaksa sıra önemli değildir ve kurul
`504 / 6 = 84` farklı biçimde seçilir. Seçilecek `k` nesneyi belirlemek, dışarıda kalacak `n − k`
nesneyi de belirler. Bu yüzden `C(n, k) = C(n, n − k)` olur; örneğin `C(9, 6) = 84`.

== Tekrarlı seçim

Aynı seçenek yeniden kullanılabiliyorsa her adımda bütün seçenekler masadadır. Kütüphane dolaplarının
şifresi 3 rakamdan oluşuyorsa `10 · 10 · 10 = 1000` farklı şifre vardır.
Rakamlarının hepsi farklı olan şifrelerin sayısı `10 · 9 · 8 = 720` olur. Buna göre rastgele verilen
bir şifrenin bütün rakamlarının farklı olma olasılığı `720/1000 = 0,72` olur.

#figure(
  table(
    columns: 4,
    align: (left, left, left, left),
    rule,
    [Sıra], [Tekrar], [Seçim sayısı], [Bu bölümdeki örnek],
    rule,
    [önemli], [var], [`nᵏ`], [dolap şifresi, 1000],
    [önemli], [yok], [`n! / (n − k)!`], [turnuva dereceleri, 504],
    [önemsiz], [yok], [`C(n, k)`], [kura kurulu, 84],
    rule,
  ),
  caption: [`n` nesneden `k` tanesini seçmenin üç yolu.],
)

#ornek(6)[poğaça kutusu][Bir kutuda 8’i peynirli, 4’ü zeytinli 12 poğaça var ve kutudan bakmadan 3
poğaça alınıyor. Eşit olasılıklı `C(12, 3) = 220` seçim vardır. Tam 2 peynirli poğaça gelen
seçimlerin sayısı `C(8, 2) · C(4, 1) = 28 · 4 = 112` olduğundan bu olayın olasılığı
`112/220 = 28/55 ≈ 0,509` olur. En az bir zeytinli gelme olasılığı için önce hiç zeytinli gelmeyen
seçimler sayılır: `C(8, 3) = 56`. Aranan olasılık `1 − 56/220 = 164/220 ≈ 0,745` bulunur.]

= Koşullu olasılık

Yeni bir bilgi geldiğinde olasılıklar değişebilir. Halı sahada rastgele seçilen seansın okul
takımlarına öncelik verilen bir seans olduğunu öğrenirsek, artık 12 seansı değil yalnızca 4, 5, 6 ve
7 numaralı seansları düşünürüz.

#tanim[koşullu olasılık][`P(B) > 0` olsun. `B` olayının gerçekleştiği bilindiğinde `A` olayının
olasılığı `P(A | B)` ile yazılır ve `P(A | B) = P(A ∩ B) / P(B)` formülüyle hesaplanır.]

Formül, örnek uzayı `B` olayına daraltır: Paydaki kesişim, `A` olayının `B` içinde kalan kısmıdır;
`P(B)` ile bölmek ise yeni örnek uzayın toplam olasılığını yeniden 1 yapar.

#ornek(7)[seanslara dönüş][Halı saha örneğinde `P(A | B) = (2/12) / (4/12) = 1/2` olur: Öncelikli 4
seansın 2’sinde öğrenci indirimi vardır. Koşulun yönünü çevirirsek `P(B | A) = (2/12) / (5/12) = 2/5`
buluruz: İndirimli 5 seansın 2’si önceliklidir. `P(A | B)` ile `P(B | A)` genellikle birbirine eşit
değildir.]

Koşul sabit tutulduğunda koşullu olasılık da üç aksiyoma uyar; örneğin `P(A′ | B) = 1 − P(A | B)` her
zaman doğrudur. Tümleyen koşulun kendisinde alınırsa böyle bir kural yoktur. Halı saha örneğinde
`P(A | B′) = 3/8` iken `1 − P(A | B) = 1/2` olur.

== Zincir kuralı

Koşullu olasılığın formülünden iki olayın birlikte gerçekleşme olasılığı elde edilir:

```
P(A ∩ B) = P(B) · P(A | B)
```

Buna zincir kuralı denir. Kural, art arda aşamalardan oluşan deneylerde kullanılır.

#ornek(8)[yıpranmış kopyalar][Rafta aynı kitabın 5 kopyası var ve bunların 2’si yıpranmış. İki
öğrenci sırayla, bakmadan birer kopya alıyor; ilk kopya rafa geri konmuyor. İki öğrencinin de sağlam
kopya alma olasılığı `3/5 · 2/4 = 6/20 = 0,3` olur. İkinci çarpan 2/4’tür, çünkü ilk sağlam kopya
alındıktan sonra rafta 4 kopya ve bunların içinde 2 sağlam kopya kalır.]

== Ağaç diyagramı

#ornek(9)[sisli sabah][İskelede sabahların %20’si sislidir. İlk vapur sisli bir sabahta 0,7
olasılıkla, sissiz bir sabahta 0,1 olasılıkla gecikir. Deneyin iki aşaması vardır: önce hava, sonra
vapur. Şekil 2 bu iki aşamayı soldan sağa gösterir.]

#figure(tree, caption: [Sisli sabah örneğinin ağaç diyagramı. Sağdaki sütunda her yolun olasılığı
yazılıdır.])

Ağaç diyagramında aynı noktadan çıkan dalların olasılıkları toplamı 1’dir. Bir yolun olasılığı, yol
üzerindeki olasılıkların çarpımıdır; bu, zincir kuralının çizilmiş hâlidir. Sabahın sisli ve vapurun
gecikmeli olma olasılığı `0,2 · 0,7 = 0,14` olur. Dört yolun olasılıkları toplandığında 1 elde edilir:
`0,14 + 0,06 + 0,08 + 0,72 = 1`.

= Bağımsızlık

Bazı bilgiler ilgilendiğimiz olay hakkında hiçbir şey söylemez. Fırında bugün kaç simit satıldığını
öğrenmek, kütüphane dolabınızın şifresi hakkında bir ipucu vermez.

#tanim[bağımsız olaylar][`P(A ∩ B) = P(A) · P(B)` eşitliğini sağlayan iki olaya bağımsız olaylar denir.
Eşitlik sağlanmıyorsa olaylar bağımlıdır.]

`P(B) > 0` ise bağımsızlık `P(A | B) = P(A)` demekle aynıdır: `B` olayının gerçekleştiğini öğrenmek
`A` olayının olasılığını değiştirmez. `A` ile `B` bağımsızsa tümleyenleri de bağımsız kalır; yani
`A` ile `B′`, `A′` ile `B` ve `A′` ile `B′` çiftlerinin her biri de bağımsızdır.

#ornek(10)[iki soru, iki cevap][Halı saha örneğinde öğrenci indirimi ile okul takımı önceliği bağımsız
mıdır? `P(A) · P(B) = 5/12 · 4/12 = 20/144` iken `P(A ∩ B) = 2/12 = 24/144` olur. İki sayı farklı
olduğu için `A` ile `B` bağımlıdır. Şimdi `C`, çift numaralı seanslar olsun: `C = {2, 4, 6, 8, 10, 12}`
ve `P(C) = 1/2`. `B ∩ C = {4, 6}` olduğundan `P(B ∩ C) = 2/12 = 1/6` bulunur. Bu sayı
`P(B) · P(C) = 1/3 · 1/2` çarpımına eşittir; `B` ile `C` bağımsızdır.]

== Ayrık olmak bağımsız olmak değildir

Olasılıkları pozitif olan iki ayrık olay bağımsız olamaz. Ayrık olaylarda `P(A ∩ B) = 0` olur, oysa
`P(A) · P(B)` çarpımı sıfırdan büyüktür. Ayrık iki olaydan birinin gerçekleştiğini öğrenince öbürünün
gerçekleşmediğini kesin olarak biliriz; bu, bağımsızlığın tam tersidir.

== İkiden fazla olay

Üç olayın bağımsız sayılması için çarpım eşitliği hem her ikilinin kesişiminde hem de üçünün
kesişiminde sağlanmalıdır. İkişer ikişer bağımsızlık tek başına yetmez.

#ornek(11)[yanaşma yönü][Bir vapur iskelenin sağ ya da sol yanına 1/2 olasılıkla yanaşıyor ve iki
yanaşma birbirini etkilemiyor. `K` ilk yanaşmanın sağda, `L` ikinci yanaşmanın sağda, `M` ise iki
yanaşmanın aynı yanda olması olsun. Üç olayın her birinin olasılığı 1/2’dir. Hangi ikisini alırsak
alalım birlikte gerçekleşme olasılıkları 1/4 olur, yani olaylar ikişer ikişer bağımsızdır. Üçünün
birden gerçekleşme olasılığı da 1/4’tür; üç olay bağımsız olsaydı bu sayı 1/8 olurdu.]

== En az bir kez

Bağımsız denemelerde “en az bir kez” sorusu tümleyenle çözülür. Bir fırındaki 3 ocağın her biri,
diğerlerinden bağımsız olarak bir gün içinde 0,1 olasılıkla arızalanıyor olsun. Hiçbir ocağın
arızalanmama olasılığı `0,9 · 0,9 · 0,9 = 0,729` olur. En az bir ocağın arızalanma olasılığı ise
`1 − 0,729 = 0,271` bulunur.

= Toplam olasılık ve Bayes teoremi

Bir olaya birden fazla yoldan ulaşılabiliyorsa, olasılığını bulmak için yolları ayrı ayrı hesaplayıp
toplarız. Bunun için önce örnek uzayı parçalara ayırmak gerekir.

#tanim[parçalanış][İkişer ikişer ayrık olan, birleşimleri `S` kümesini veren ve her birinin olasılığı
pozitif olan `B₁, B₂, …, Bₙ` olaylarına örnek uzayın bir parçalanışı denir.]

#kural[Toplam olasılık formülü][`B₁, B₂, …, Bₙ` bir parçalanış ise herhangi bir `A` olayının
olasılığı şu toplamla bulunur:

```
P(A) = P(B₁) · P(A | B₁) + P(B₂) · P(A | B₂) + … + P(Bₙ) · P(A | Bₙ)
```]

Formül, `A` olayının her parçadaki koşullu olasılığını o parçanın olasılığıyla ağırlıklandırır.
İskelede sabahlar sisli ve sissiz olarak ikiye ayrılır; ilk vapurun gecikme olasılığı
`0,2 · 0,7 + 0,8 · 0,1 = 0,22` bulunur.

#kural[Bayes teoremi][Olasılıkları pozitif olan `A` ve `B` olayları için koşul şöyle çevrilir:

```
P(B | A) = P(B) · P(A | B) / P(A)
```]

Nedenden sonuca giden olasılıkları biliyorsak Bayes teoremi sonuçtan nedene giden olasılığı verir.
Bilgi gelmeden önceki `P(B)` değerine önsel olasılık, bilgi geldikten sonraki `P(B | A)` değerine
sonsal olasılık denir. Paydayı genellikle toplam olasılık formülü verir.

#ornek(12)[vapur gecikti][İlk vapurun geciktiğini duyduk, ama havayı görmedik. Sabahın sisli olma
olasılığı `0,14 / 0,22 = 7/11 ≈ 0,636` olur. Sis için önsel olasılık 0,20 iken gecikme haberi bu
olasılığı 0,636’ya çıkarmıştır.]

#ornek(13)[yanık simitler][Bir fırında simitlerin %50’si sabah, %30’u öğle, %20’si akşam vardiyasında
pişiyor. Yanık simit oranı sabah %2, öğle %3, akşam %6’dır. Rastgele alınan bir simidin yanık olma
olasılığı `0,50 · 0,02 + 0,30 · 0,03 + 0,20 · 0,06 = 0,031` olur. Yanık çıkan bir simidin akşam
vardiyasından gelme olasılığı `0,012 / 0,031 = 12/31 ≈ 0,387` bulunur. Akşam vardiyası simitlerin
yalnızca beşte birini pişirdiği hâlde yanık simitlerde en büyük pay onundur.]

== Nadir durumlar ve yanlış alarm

#ornek(14)[kapı alarmı][Kütüphaneden çıkanların %1’inin çantasında ödünç kaydı yapılmamış bir kitap
vardır. Kapı alarmı böyle bir kitabı 0,95 olasılıkla yakalar; çantada kayıtsız kitap yokken de 0,04
olasılıkla yanlışlıkla çalar. On bin çıkış düşünelim ve beklenen sayıları yazalım. Çıkışların
100’ünde kayıtsız kitap vardır ve alarm bunların 95’inde çalar. Kalan 9900 çıkışın 396’sında alarm
yanlışlıkla çalar. Böylece `95 + 396 = 491` alarmın yalnızca 95’i gerçektir. Alarm çaldığında çantada
kayıtsız kitap olma olasılığı `95/491 ≈ 0,193` bulunur.]

Alarmın 0,95’lik yakalama oranı ile 0,193’lük sonsal olasılık birbirinden çok uzaktır. Aranan durum
nadirse, az görülen yanlış alarmlar bile gerçek alarmlardan sayıca fazla olabilir. Bir testin
sonucunu yorumlarken testin başarısı kadar önsel olasılığa da bakılır.

= Kesikli rastgele değişkenler

Bir deneyin sonucundan çok, o sonuca karşılık gelen bir sayıyla ilgilendiğimiz olur. İki seferin
hangisinin geciktiği yerine kaç seferin geciktiğini sormak böyledir.

#tanim[rastgele değişken][Örnek uzaydaki her sonuca bir gerçek sayı veren fonksiyona rastgele değişken
denir. Alabileceği değerler sonlu ya da sayılabilir sonsuz çoklukta olan rastgele değişkene kesikli
rastgele değişken denir.]

İki sefer örneğinde `X`, geciken sefer sayısı olsun. Bu fonksiyon ZZ sonucuna 0, ZG ve GZ sonuçlarına 1,
GG sonucuna 2 verir. `X = 1` yazdığımızda `{ZG, GZ}` olayını kastederiz.

#tanim[olasılık fonksiyonu][Kesikli bir `X` için her `x` değerine `P(X = x)` olasılığını veren
fonksiyona `X` değişkeninin olasılık fonksiyonu denir. Olasılık fonksiyonunun değerleri negatif olamaz
ve toplamları 1’dir.]

#ornek(15)[günde kaç çay][Bir öğrencinin bir günde çay ocağından aldığı çay sayısı `X` olsun. `X`
değişkeni 0, 1, 2, 3 ve 4 değerlerini sırasıyla 0,10, 0,25, 0,35, 0,20 ve 0,10 olasılıkla alıyor.
En olası değer 2’dir. Öğrencinin bir günde en az 3 çay alma olasılığı
`P(X ≥ 3) = 0,20 + 0,10 = 0,30` olur.]

#figure(bars, caption: [Günlük çay sayısının olasılık fonksiyonu. Olasılıklar çubukların üzerinde
yazılıdır.])

#tanim[birikimli dağılım fonksiyonu][`F(x) = P(X ≤ x)` ile tanımlanan `F` fonksiyonuna `X` değişkeninin
birikimli dağılım fonksiyonu denir. `F` hiçbir zaman azalmaz ve değerleri 0 ile 1 arasında kalır.]

Kesikli bir değişkende `F` basamak basamak yükselir ve her basamağın yüksekliği o değerin olasılığıdır.
Çay örneğinde `F(1) = 0,35`, `F(2) = 0,70` ve `F(3) = 0,90` olur. Bir değerden büyük olma olasılığı
tümleyenle bulunur: `P(X > 2) = 1 − F(2) = 0,30`.

= Beklenen değer ve varyans

Bir dağılımı iki sayıyla özetlemek isteseydik, birincisi merkezini, ikincisi yayılımını anlatırdı.
Beklenen değer ve varyans bu iki işi görür.

#tanim[beklenen değer][Kesikli bir `X` değişkeninin beklenen değeri, alabileceği değerlerin
olasılıklarıyla çarpılıp toplanmasıyla bulunur ve `E(X)` ile gösterilir:

```
E(X) = Σ x · P(X = x)
```

Toplam, `X` değişkeninin alabileceği bütün `x` değerleri üzerinden alınır. Değerlerin sayısı sonsuzsa
bu toplamın mutlak yakınsak olması gerekir.]

Çay örneğinde 0 değerinin katkısı yoktur ve beklenen değer
`1 · 0,25 + 2 · 0,35 + 3 · 0,20 + 4 · 0,10 = 1,95` olur. Beklenen değer, değişkenin alabileceği
değerlerden biri olmak zorunda değildir; kimse bir günde 1,95 çay almaz. Bu sayı, uzun süre tutulan
günlük kayıtların ortalamasının yaklaşacağı yeri gösterir.

#ornek(16)[çekiliş][Çay ocağı, tanesi 10 liradan 200 çekiliş bileti satıyor. Bir bilete 1000 lira, beş
bilete 100’er lira ödül çıkacak. Bir biletin beklenen ödülü `(1000 + 5 · 100) / 200 = 7,5` liradır.
Bilet fiyatı düşülünce beklenen net kazanç `7,5 − 10 = −2,5` lira olur. Beklenen net kazancı 0 olan
oyuna adil oyun denir; bu çekiliş adil değildir.]

== Beklenen değerin doğrusallığı

`a` ve `b` sabit sayılar olmak üzere `E(a · X + b) = a · E(X) + b` olur. İki rastgele değişkenin
toplamı için de `E(X + Y) = E(X) + E(Y)` eşitliği geçerlidir. Toplam kuralı için `X` ile `Y`
değişkenlerinin bağımsız olması gerekmez.

== Varyans ve standart sapma

#tanim[varyans][Bir rastgele değişkenin beklenen değerinden sapmasının karesinin beklenen değerine
varyans denir. `μ = E(X)` ise `Var(X) = E((X − μ)²)` olur. Varyansın kareköküne standart sapma denir ve
`σ` ile gösterilir.]

Hesapta genellikle daha kısa olan yol, karenin beklenen değerinden beklenen değerin karesini
çıkarmaktır: `Var(X) = E(X²) − (E(X))²`. Varyans hiçbir zaman negatif
olmaz; değişken tek bir değeri 1 olasılıkla alıyorsa varyansı 0’dır. Standart sapma, değişkenle aynı
birimdedir; varyansın birimi ise bu birimin karesidir.

#ornek(17)[çay sayısının yayılımı][Çay örneğinde karelerin beklenen değeri
`1 · 0,25 + 4 · 0,35 + 9 · 0,20 + 16 · 0,10 = 5,05` olur. Beklenen değerin karesi
`1,95 · 1,95 = 3,8025` olduğundan varyans `5,05 − 3,8025 = 1,2475` bulunur. Standart sapma bu sayının
karekökü, yaklaşık 1,12 çaydır.]

Sabit bir sayıyla çarpmak varyansı o sayının karesiyle çarpar, sabit bir sayı eklemek ise varyansı
değiştirmez: `Var(a · X + b) = a² · Var(X)`. Her `x` ve `y` değeri için `X = x` ile
`Y = y` olayları bağımsızsa `X` ile `Y` değişkenlerine bağımsız denir. Bağımsız `X` ve `Y` için
`Var(X + Y) = Var(X) + Var(Y)` olur. Farkın varyansı da aynı toplama eşittir:
`Var(X − Y) = Var(X) + Var(Y)`.

#ornek(18)[günlük harcama][Öğrenci her çay için 15 lira, ayrıca o gün çay alsa da almasa da 5 lira masa
ücreti ödüyor. Günlük harcaması `Y = 15 · X + 5` liradır. Beklenen harcama
`15 · 1,95 + 5 = 34,25` lira olur. Varyans `225 · 1,2475 = 280,6875`, standart sapma yaklaşık 16,75
liradır. Masa ücreti beklenen değeri 5 lira artırır ama yayılımı etkilemez.]

= Bernoulli, binom ve geometrik dağılım

Bazı deney kalıpları çok sık karşımıza çıkar; dağılımlarını her seferinde yeniden kurmak yerine
adlarıyla anarız. Bu bölümdeki üç dağılım Bernoulli denemelerinden kurulur.

#tanim[Bernoulli dağılımı][Yalnızca iki sonucu olan denemeye Bernoulli denemesi denir. İlgilendiğimiz
sonuca başarı adı verilir ve olasılığı `p` ile gösterilir. Başarıda 1, başarısızlıkta 0 değerini alan
rastgele değişkenin dağılımına `p` parametreli Bernoulli dağılımı denir.]

Bernoulli dağılımının beklenen değeri `p`, varyansı `p · (1 − p)` olur. Varyans en büyük değerini
`p = 1/2` iken alır ve bu değer 0,25’tir. Buradaki “başarı” bir övgü değildir; bir rezervasyonun iptal
edilmesini sayıyorsak başarı, iptalin kendisidir.

#tanim[binom dağılımı][Başarı olasılığı `p` olan `n` bağımsız Bernoulli denemesindeki toplam başarı
sayısının dağılımına binom dağılımı denir. `k = 0, 1, …, n` için olasılık fonksiyonu şöyledir:

```
P(X = k) = C(n, k) · pᵏ · (1 − p)ⁿ⁻ᵏ
```
]

Formüldeki `C(n, k)`, başarıların `n` denemenin hangilerine düştüğünü sayar; kalan çarpım, böyle
belirli bir dizilişin olasılığıdır. Binom dağılımının beklenen değeri `n · p`, varyansı
`n · p · (1 − p)` olur.

Binom modelini kullanmadan önce dört şeyi denetleyin: Deneme sayısı baştan bellidir, her denemenin
iki sonucu vardır, başarı olasılığı denemeden denemeye değişmez ve denemeler birbirinden
bağımsızdır.

#ornek(19)[iptal edilen rezervasyonlar][Halı sahada bir akşam için 4 rezervasyon vardır ve her biri
diğerlerinden bağımsız olarak 0,3 olasılıkla iptal edilir. İptal sayısı `X`, `n = 4` ve `p = 0,3`
parametreli binom dağılımına uyar. Hiç iptal olmama olasılığı `0,7 · 0,7 · 0,7 · 0,7 = 0,2401` olur. Tam
2 iptal olasılığı `6 · 0,09 · 0,49 = 0,2646` olur; 6 sayısı `C(4, 2)` değeridir. Beklenen
değer `4 · 0,3 = 1,2`, varyans `4 · 0,3 · 0,7 = 0,84` olur.]

#figure(
  table(
    columns: 6,
    align: center,
    rule,
    [`k`], [0], [1], [2], [3], [4],
    rule,
    [`P(X = k)`], [0,2401], [0,4116], [0,2646], [0,0756], [0,0081],
    rule,
  ),
  caption: [Dört rezervasyondaki iptal sayısının dağılımı. Olasılıkların toplamı 1’dir.],
)

En az 2 iptal olma olasılığı tümleyenle kısa yoldan bulunur: `1 − 0,2401 − 0,4116 = 0,3483`.

== Geometrik dağılım

#tanim[geometrik dağılım][Başarı olasılığı `p` olan bağımsız Bernoulli denemeleri ilk başarıya kadar
sürdürülsün. İlk başarının geldiği denemenin sıra numarasının dağılımına geometrik dağılım denir.
`k = 1, 2, 3, …` için olasılık fonksiyonu şöyledir:

```
P(X = k) = (1 − p)ᵏ⁻¹ · p
```
]

Geometrik dağılımın beklenen değeri `1/p`, varyansı `(1 − p) / p²` olur. Bazı kaynaklar denemeleri
değil, ilk başarıdan önceki başarısızlıkları sayar; o tanımda beklenen değer `(1 − p) / p` çıkar. Bu
notta başarının geldiği deneme de sayılır.

#ornek(20)[boş masa][Kütüphaneye her uğrayışınızda boş masa bulma olasılığınız 0,25 olsun ve uğrayışlar
birbirinden bağımsız olsun. Boş masayı tam üçüncü uğrayışta bulma olasılığı
`0,75 · 0,75 · 0,25 ≈ 0,141` olur. İlk üç uğrayışta bulamama olasılığı `0,75 · 0,75 · 0,75 ≈ 0,422`
çıkar. Boş masa bulana kadar beklenen uğrayış sayısı `1 / 0,25 = 4`, varyans ise
`0,75 / 0,0625 = 12` olur.]

Geometrik dağılım hafızasızdır: Şimdiye kadar kaç kez başarısız olduğunuz, bundan sonra gereken
deneme sayısının dağılımını değiştirmez. Üç kez boş masa bulamamış olmanız dördüncü uğrayıştaki
olasılığı yükseltmez; o olasılık yine 0,25’tir.

= Büyük sayılar yasası

Bir olayın göreli sıklığı, olayın gerçekleşme sayısının deneme sayısına bölümüdür. İskelede 25 sabahın
6’sı sisli geçtiyse sisin göreli sıklığı `6/25 = 0,24` olur. Olasılık modeldeki sabit
sayıdır; göreli sıklık ise gözlemden gözleme değişir.

#kural[Büyük sayılar yasası][Küçük bir pay seçelim. Aynı dağılımdan gelen bağımsız gözlemlerin
sayısı arttıkça, gözlemlerin ortalaması ile beklenen değer arasındaki farkın bu payı aşma olasılığı
sıfıra yaklaşır. Göreli sıklık da bir ortalamadır; her denemeye başarıda 1, başarısızlıkta 0
yazarsak bu sayıların ortalaması göreli sıklığı verir. Bu nedenle göreli sıklık, deneme sayısı
büyüdükçe olayın olasılığına yaklaşır.]

Neden böyle olduğunu varyans açıklar. Varyansı `Var(X)` olan `n` bağımsız gözlemin ortalamasının
varyansı `Var(X) / n` olur; gözlem sayısı arttıkça ortalama daha az oynar. Standart sapma ise gözlem
sayısının kareköküyle küçülür. Ortalamanın standart sapmasını yarıya indirmek için gözlem sayısını 4
katına çıkarmak gerekir.

#ornek(21)[sisli sabahların oranı][Her sabah diğerlerinden bağımsız olarak 0,2 olasılıkla sisli olsun.
Tek bir sabah için varyans `0,2 · 0,8 = 0,16`, standart sapma 0,4’tür. 100 sabahlık bir kayıtta sisin
göreli sıklığının beklenen değeri 0,2, standart sapması `0,4 / 10 = 0,04` olur. Kayıt 400 sabaha
uzatılırsa standart sapma `0,4 / 20 = 0,02` olur.]

#figure(
  table(
    columns: 5,
    align: (left, center, center, center, center),
    rule,
    [Gözlenen sabah sayısı], [25], [100], [400], [1600],
    rule,
    [Göreli sıklığın standart sapması], [0,08], [0,04], [0,02], [0,01],
    rule,
  ),
  caption: [Gözlem sayısı 4 katına çıktıkça standart sapma yarıya iner.],
)

== Yasa geçmişi telafi etmez

Büyük sayılar yasası, art arda gelen aynı sonuçların ileride dengeleneceğini söylemez. Kaydın ilk 10
sabahının hepsi sisli geçmiş olsun; bu, beklenen 2 sisli sabahtan 8 fazladır. Sonraki 990 sabahta
beklenen sisli sabah sayısı yine `990 · 0,2 = 198` olur ve 1000 sabahın sonunda beklenen toplam 208’dir.
Baştaki fazlalık silinmez, ama göreli sıklığın beklenen değeri `208/1000 = 0,208` olur ve bu sayı
0,2’ye çok yakındır. Sapma telafi edilmez, kalabalığın içinde önemini yitirir.

= Sık yapılan hatalar

Aşağıdaki hatalar önceki bölümlerdeki kuralların yanlış yerde kullanılmasından doğar. Her birinin
yanında doğrusu ya da hatanın nasıl fark edileceği yazılıdır.

#kural[Ayrık olayları bağımsız sanmak][Ayrık olaylar birlikte gerçekleşemez; bağımsız olaylar ise
birbirini etkilemez. Soruda “aynı anda olamaz” yazıyorsa `P(A ∩ B) = 0` alınır, `P(A) · P(B)` çarpımı
alınmaz.]

#kural[Koşulun yönünü karıştırmak][Kapı alarmı örneğinde kayıtsız kitap varken alarmın çalma olasılığı
0,95, alarm çalmışken kayıtsız kitap olma olasılığı ise 0,193’tür. “Bilindiğine göre” ifadesinden
hemen önceki bilgi, dikey çizginin sağına yazılır.]

#kural[Her listeyi eşit olasılıklı saymak][İki seferde geciken sefer sayısı 0, 1 ya da 2 olabilir,
ama bu üç sonucun olasılığı 1/3 olmak zorunda değildir. ZZ, ZG, GZ ve GG eşit olasılıklıysa tam bir
gecikme olasılığı 1/2 olur.]

#kural[Kesişimi iki kez saymak][“`A` veya `B`” sorusunda olasılıkları toplayıp bırakmak, yalnızca
olaylar ayrıksa doğrudur. Toplam 1’i geçiyorsa kesişim kesinlikle unutulmuştur.]

#kural[Sırayı gereksiz yere saymak][Kurul ya da ekip seçerken sıra önemli değildir ve kombinasyon
kullanılır. Yerine permütasyon yazmak sonucu `k!` kat büyütür.]

#kural[“En az bir” için olasılıkları toplamak][Üç ocağın her biri 0,1 olasılıkla arızalanıyorsa en
az bir arıza olasılığı 0,3 değil 0,271’dir. Toplama, birden fazla ocağın arızalandığı günleri
fazladan sayar.]

#kural[Varyansı beklenen değer gibi ölçeklemek][`E(3 · X) = 3 · E(X)` doğrudur, ama
`Var(3 · X) = 9 · Var(X)` olur. Bağımsız iki değişkenin farkında varyanslar çıkarılmaz, toplanır.]

#kural[Karenin beklenen değeri ile beklenen değerin karesini eşitlemek][Çay örneğinde birincisi 5,05,
ikincisi 3,8025’tir. Aradaki fark varyansın kendisidir.]

= Alıştırmalar

Çözümler bilerek verilmemiştir. Her soruda önce örnek uzayı ya da rastgele değişkeni yazın, sonra
hangi kuralı neden kullandığınızı bir cümleyle belirtin.

+ Çay ocağında bir müşteri bardak boyunu (küçük ya da büyük) ve şeker sayısını (0, 1 ya da 2) seçiyor.
  Örnek uzayı yazın. Kaç sonuç, kaç olay vardır?
+ Örnek 2’deki halı sahada `D = {10, 11, 12}` gece seansları olsun. `A` ile `D` ayrık mıdır, bağımsız
  mıdır? `P(A ∪ D)` kaçtır?
+ Bir ankette 50 öğrencinin 28’i sabah, 21’i akşam, 9’u iki vakitte de çalıştığını söylüyor. Rastgele
  seçilen bir öğrencinin ne sabah ne akşam çalışma olasılığı nedir?
+ Bir kulübün 10 üyesi arasından bir başkan, bir yardımcı ve bir sayman kaç farklı biçimde seçilir?
  Görev ayrımı olmasaydı 3 üye kaç farklı biçimde seçilirdi?
+ Bir tepside 6 sade, 4 kakaolu kurabiye var. Bakmadan alınan 2 kurabiyeden en az birinin kakaolu
  olma olasılığı nedir?
+ `P(A) = 0,5`, `P(B) = 0,4` ve `P(A ∪ B) = 0,7` ise `A` ile `B` bağımsız mıdır? `P(A | B′)` kaçtır?
+ Günlerin %30’u rüzgârlıdır. Akşam seferi rüzgârlı günlerde 0,4, diğer günlerde 0,05 olasılıkla iptal
  ediliyor. Seferin iptal olma olasılığı nedir? Sefer iptal olduysa günün rüzgârlı olma olasılığı nedir?
+ `X` değişkeni 1, 2, 3 ve 4 değerlerini sırasıyla `c`, `2 · c`, `3 · c` ve `4 · c` olasılıkla alıyor. Önce
  `c` sayısını, sonra `E(X)` ve `Var(X)` değerlerini hesaplayın.
+ Bir öğrenci 4 ödevin her birini, diğerlerinden bağımsız olarak 0,9 olasılıkla zamanında teslim ediyor.
  En az 3 ödevi zamanında teslim etme olasılığı nedir?
+ Fırındaki tartı her sabah, diğer sabahlardan bağımsız olarak 0,2 olasılıkla ayar istiyor. İlk ayarın
  ikinci sabah gerekme olasılığı nedir? İlk ayar ortalama kaçıncı sabah gerekir?
+ `X` ile `Y` bağımsız, `Var(X) = 4` ve `Var(Y) = 9` olsun. `2 · X − Y + 3` değişkeninin varyansını ve
  standart sapmasını bulun.
+ Başarı olasılığı 0,5 olan bağımsız denemelerde göreli sıklığın standart sapmasının 0,05 olması için
  kaç deneme gerekir?

#v(1.6em, weak: true)
#line(length: 100%, stroke: hairline)
#v(0.7em, weak: true)
#text(size: 9.5pt, fill: muted)[Bu not Sınav kampı projesi için sıfırdan yazılmıştır ve CC BY 4.0
lisansıyla paylaşılır.]
