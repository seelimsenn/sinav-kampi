# Dersler, soru-cevap ve sınavlar nasıl değerlendiriliyor

**Türkçe** · [English](criteria.md)

Bu, ölçümden önce yazılan [İngilizce kuralların](criteria.md) sonradan yapılmış çevirisidir; esas olan
İngilizce metindir.

Hiçbir şey ölçülmeden önce yazıldı. Bir sonuç ancak bu kurallara göre sayılır.

## Belgeler

- **Ayar için:** `sample/` içindeki örnek not ve yazarın bilgisayarında kalan gerçek bir ders slaytı.
  Bunların çıktısına bakıldıktan sonra istemler (modele verilen talimatlar) ve kontroller değiştirilebilir.
- **Ayrı tutulan:** `sample/` içinde, kod dondurulduktan sonra yazılan ikinci bir not. Bir kez çalıştırılır
  ve sonrasında hiçbir şey değiştirilmez. README'de yalnız ayrı tutulan notun sayıları sonuç diye verilir.

## Soru-cevap: üç soru

Bu sırayla, tek bir konuşmada sorulur.

| Soru | Ancak şu durumda geçer |
|---|---|
| "örnek N'i açıkla, anlamadım" | çözümün her adımı yerinde ve sırasında, son sayı doğru, sayfalara bağlantı var, yanlış bir şey söylenmiyor |
| "daha ayrıntılı açıkla" | aynı örnek hakkında, ilk cevaptan fazlasını söylüyor, "belgede yok" demiyor, yanlış bir şey söylenmiyor |
| "<ana kavram> nedir" | önce tanım geliyor, metin tek bir anlatım gibi okunuyor, hiçbir şey iki kez söylenmiyor, formül doğru |

## Dersler: beş konu

Bir ders, notla karşılaştırılarak okunduğunda bunların hepsi tutuyorsa **kusursuzdur**:

1. konunun ne olduğunu ve ne işe yaradığını sade sözlerle söylüyor;
2. her formül doğru ve içindeki her sembol açıklanmış;
3. konuda notun çözümlü bir örneği varsa, adım adım ve doğru sonuçla çözülmüş;
4. "sık yapılan hata" gerçekten bir hata;
5. kendini deneme sorusunun cevabı doğru;
6. içindeki hiçbir ifade yanlış değil;
7. nottan geldiği işaretlenen her cümle, söylediği sayfada var.

## Sınavlar: yirmi soru

Onar soruluk iki sınav, biri Orta, biri Zor. Her soru elle çözülür.

Bir soru, bunların hepsi tutuyorsa **kusursuzdur**:

- yalnız sorudan ve dersin formüllerinden cevaplanabiliyor;
- tam olarak bir şık doğru (şık yoksa işaretli cevap doğru);
- yazılan çözümün her adımı doğru;
- dili anlaşılır bir Türkçe (ya da notun dili);
- aynı sınavdaki başka bir soruyla aynı bilgiyi ölçmüyor;
- tek bir kelimeyi hatırlamaktan fazlasını istiyor.

Her soru **kusursuz**, **kusurlu** (kullanılabilir, ama yukarıdaki maddelerden biri tam tutmuyor) ya da
**yanlış** (işaretli cevap ya da çözüm yanlış, ya da soru cevaplanamıyor) sayılır.

**Hedefler:** her sınavda istenen 10 sorudan en az 9'u verilir ve verilen soruların en az %85'i
kusursuzdur. Tutmayan bir hedef olduğu gibi bildirilir.

## Modeller

`qwen3.5:4b`, `qwen3.5:9b` ve `gemma4:12b` aynı küçük kümeyi alır: iki formüllü sayfayı resminden okumak,
bir ders yazmak ve dört hesap sorusu yazmak. Karşılaştırılanlar: iş başına saniye, yüklüyken kullanılan
bellek (16 GB'lık bilgisayar) ve elle bulunan hatalar.
