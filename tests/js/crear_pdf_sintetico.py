import zlib
rows=[(700,"Nº de Asuntos | Resumenes por Provincias  VALENCIA"),(680,"Año:  2019  Trimestre   1 al 4")]
lines=[]
def bt(x,y,t): lines.append(f"BT\n/F1 9 Tf\n1 0 0 1 {x} {y} Tm\n[({t})] TJ\nET")
bt(100,700,"Nº de Asuntos"); bt(300,700,"Resumenes por Provincias VALENCIA")
bt(100,680,"Año:  2019     Trimestre   1 al 4")
bt(100,660,"Jurisdicción Civil ( 1 ):")
def row(y,label,nums):
    bt(100,y,label)
    for i,n in enumerate(nums): bt(300+40*i,y,n)
row(640,"Jdos. 1ª Instancia",["35","22.497","9.048","258,51","8.467","241,91","22.979","656,54"])
row(620,"Jdos. de lo Mercantil",["3","3.445","647","215,67","577","192,33","3.492","1.164,00"])
row(600,"TOTAL",["38","25.942","9.695","255,13","9.044","238,00","26.471","696,61"])
bt(100,580,"Jurisdicción Social:")
row(560,"Jdos. de lo Social",["16","19.403","5.390","336,88","3.203","200,19","20.813","1.300,81"])
row(540,"TOTAL",["17","19.403","5.390","317,06","3.203","188,41","20.813","1.224,29"])
bt(100,500,"Fecha Informe: 12 dic. 2019")
content="\n".join(lines).encode('latin1')
comp=zlib.compress(content)
pdf=b"%%PDF-1.7\n4 0 obj\n<</Filter/FlateDecode/Length %d>>\nstream\n"%len(comp)+comp+b"\nendstream\nendobj\n%%EOF\n"
open(__import__('sys').argv[1],'wb').write(pdf)
