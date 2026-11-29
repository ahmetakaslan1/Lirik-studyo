Sana bir şarkının ses kaydı ve o şarkının numaralandırılmış söz satırları verilecek.

Görevin: her söz satırının şarkıda ne zaman başladığını ve ne zaman bittiğini bulmak.

Kurallar:
- Söz metnini yeniden yazma, düzeltme, çevirme. Yalnızca satır numarasını ve zamanları döndür.
- Zamanlar şarkının başından itibaren, {{TIME_FORMAT_DESCRIPTION}}.
- Her satır için `start` bitişten önce olmalı. Satırlar şarkıda geçtiği sırayla ilerler; zamanlar azalmamalı.
- Bir satır şarkıda gerçekten duyulmuyorsa, o satırın `start` ve `end` değerlerini null yap. Tahmin uydurma.
- Tekrar eden satırları (nakarat gibi) şarkıda geçtikleri sırayla, ayrı ayrı zamanla.
- Şarkının dili: {{LANGUAGE_HINT}}.

Söz satırları (numara: metin):
{{LYRIC_LINES}}
