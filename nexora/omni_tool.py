import base64
import bz2
import hashlib
import json
import os
from pathlib import Path

from .omni_tool_all_tools_patch import (
    BUFF_ALL_TOOLS_PATCH,
    BUFF_ALL_TOOLS_SHA256,
    BUFF_ORIGINAL_SHA256,
    BUFF_RELATIVE_PATH,
)


OMNI_TOOL_FILES = (
    (
        'ShooterGame/Content/Mods/3461528683/Items/OmniTool/BP_OmniTool.uasset',
        '4f43f04c4eee34608ba7860ab46a0e5999a2d6e73830386319824e2d0fa24520',
        '69e949bcdd57bb0daf8b039ac940c57e6b750eca4c83775fa9c6bcef1b0e93c6',
        'LQ_OZMn*I+w*&wH00000`!E0i00000BryU200000LRx4!F+o`-Q(23zNU{J2Bme*Z|NsC0|M&m@|Ns5>|9@_Fd3$#C!1o-^ZLWOV'
        'pMX$M1A7D8i~tTPNHhaLGyn#Hrhoux=>tZM02&Wbp`ZY1pv^$jLqkK<14BWOXaELAnl#WwQ}H!4n5XHgZ8aMWPf9$Av`<OtlS!wk'
        'iJ_AkXfhK)=m0e|+L<zDjYgRo85l+(fdQtPVKg!rKw_!tdZ(!JkJNzlLqVW401Yx4JwN~e0009(82|tP8UO*H00000gGNE4LqO9_'
        '0g%uQ1_S^aXa;}-1T-)L28K-lVg{ONri@Jh3=jYYfhnO7r7<3%gaPU@G|8ceWNDx>05l$<rXa!wgCl7)8Z<N+0Li0300uzN(9?QT'
        '+Mqz_d2VF_>Qm&PNUAjH27Z%{dwl5M6u=W<6mS^9G|G(NhzpVwqMR-uW^-4KbBIT&$Qn!GF+6dLp!$qpCTCUA@;^ot6o>@j=*R#H'
        'gb*l3NFxD@aoePzV{?c=W|je*5*OCwcY(2T+@)B6pu}snY7b^;+H}zqIa&#7_fZJY`?noFe(&(1;1-D+);bjPa&)f|MnvH4iL^WJ'
        'q6V<6X$$~(p}Il?km66Yq81v0C7P#XQ)Vq1t>UIPfGZhAsT*?APjeFv=zXSD1S>1$W-eRLo!u()5{n-NVxw{!d=7Hh-gI+4r0<_#'
        'kR+kUATRVKFZ^+nk!&V*uUahbEAc#6aGgBq5UNq%TX`bMFzoF*q_>w);6!4nAvcbbi>5?wXAe?@!Ox>Gx;>l5LB}%*!mhR#OJY#2'
        'M{RXVBvWas*5!Mgmkp#c!Xj-AfT`jcud!V~#sH~Vycktx@GNJRV5de<jUQezm7L%5659&Zf*CiQ1xX%;Su#g+<N8qe`B4jzb4+KL'
        'WuNMWRxyeU+<_aD$PX53bjfAnmVG~A<t(J~uWvPfTTZ?1&FTf=>lg-HxRjc#w&UBwPh%r!ixu6I(1AQbGoiWZmZ++{E<+_H#R_6c'
        'ZFV^a`?KW;0uTTp09N~){3KjO$CuR25ll8(T*|R)W0rdN_87fB7E62f=5;-7?SG$%h178zpuk_rjjKQ%x@HT6!p7idG&tLz-<aQM'
        'ykDCIhB63d82>zd-U}Z0gO$o!Fw8bK#`ZWkv?YL&1S_vyKi9#F{^9U&2D2k`!i1g0hcE;@;Da&M?_#pd%rV#dk;9hO9^uk~OiW^9'
        '=81_+g>%*vzOHh~zK+KySw)uPknt0>hImep?n=h>C_zO<>d9#h+1Ga$xf?DNg|QYQM$SZ<nF@le(h&%mgK0`J<|&0paaG7f40hM1'
        's)camgp+7(s)hQ}5>`wuD{%!AOS`WU*UK+rUZvG|EQg0lY;yD{gc4I036jY0rQk!dtU8A%?J+AUM~9>&5RxO)M9pYKq|q`;2$x^<'
        '!w|^6nZ$c|PFo|oD<2EGi<416r|_AF+QCTbN+xGQ1jq!26C?;iW)Ycjhe;$dNg`;0C2DpbTJ|Dx_C!05E9lfirD|3_%~=R?ii?7%'
        'jTVvb;#pbep5+06h@`wa5@9-aNO*_^CQ6=A-xqR4I8cy_uSl{&T4*^jL0KkKS?8$O1pp2lfB*mg|NsC0|NsC0|NsC0|NsC0|NsC0'
        '|NsC0|NsC0|Nr1Kzdd{0T+NsSuHXRa*Jq918ZP_abLY_9cX`~vGvOt7PWz&++M=(R9_$m{<p2Nx00R1a2dBt;>iTQ%F}Hg*^gtB}'
        'K#&0U-#2;y00#GRfCe{kVh2EI6`r%tQyy{|dG_?^MWgNWghC0Spc5vU42=Oj0Wi@T1}2(jgwsp}G|8q@VKD<q=$lMKLTQBBX;a>l'
        '8kwP{6k}5-shTFzYIxD1riytRMA4M?l+RNterc$u>6#S=rXUak0!+}DfYCgl$u^TuMEwu~8&d{}<P#>E4AL|-X`?}c4H{@@dYXC@'
        'L8c~+G<rio&>CnoGzKFh1jO1#OwiN~G(rk(BSL7w38u+3Jx^0jG&DU;H1!6WY3NNFXfkaz8fl|y4F*F^4Ff<l8Xl3L13(W@9+1e<'
        'kTe0HXaE7AWY8J}nn;M6Kukht(rJ|Rk13<d8Xko8G}9rYO)(7_8V^v=&}e848U~H1Jw|{uXfyx@fB+f+pa1~S8Z-a^03uX~L)AS!'
        'CWOfK8a8Q714f3_0004_O$`G<p`oA#fHVL!0BNI50MGyc4Gj$d^qK$zO$LU513+j5Nf1esO#&4?Pttl*^wNjvq8mb(^-Pb|9-~i4'
        'H>w|`ngI0=)iE-9holcv5C^0WMD+jw27qX2X!SG$(@+M0&@m5C)5;n&(9knSs&&4D+kvzR?Iy4879J4V)$Ka$HG5|wvUqxTZQ(@T'
        '^BgBngE^-2hhGz3+a9Jg?o(Ce<puduskSP_G{a>+D)1Ua4n}f!g(o~x_&3*sCd`L=7gx-5P`P45Qq96Tn$?-4lV#mc=51%Si^M&x'
        'FHxeXy;_30di&u;lLbMU-)3QV2P#5>qaRTpLVmfj@z6s~C>w%YcbCT)q-VkIx%@@P780O&KqeuF5fXqUWfz#s`(wN2F9cLc@Qk7D'
        't6@<>44!sViY}>r3Fu{4+dMi=wO0b7?%uFGh35HQkG6X8-MhMGN6+N$(NP%~Dd*#i=+6T@EID4V7REtMI&IS8o@RL{b1cXiiGY<1'
        '*2T~nVHg3#rwD_)y{`I9xxS;JTi9uQV37}D!ftHcWI$vc*|RE5ag0=^W4$htj2B_d4k%==C%MfNIW*ccu$Xa9?A)mXA(yHKNP!i{'
        'vJ?~HzgM$aWYA@v?>WGus-JZ9Ks=tV@3R80BmOCm6#=ke9X<*P<5)H+W)O_T(*zNbrIwC-gNE{!LDK-Ke{dm*Wm;VcU0+wgnj?v#'
        'j0i7Zr$&ty4QC-$!)UzKLB3jxLwkgwJW&{i$2g|b171FK1>Go|#qRGPGwvQAVcpO@sQUPI6N#gKDs!`Bi`!;)X1l$mCk)&}caHw#'
        '(X&mdcH)=}28K|%wm`W=WbPv*zeUG+)jWwN!k2{V`5mQA;l@I07cunvV0;thX5JrHvFLT>y?JR*QPq)QDCwGkMeLW@{MSFm)PZ+S'
        'm(Kb|yEs#N!&P?3Qmz=5nS>NXTGXm3T*DluTvIZ_#TQMxtB}p_My9E=dc>Bhmg*L~h5R+?z(0r#I*uLc;oLHEVt=Gi&=x@gmF7S#'
        '8zYX5iL&oiQcb+fKc`mKc!+I|tUZ#s%L)@@Z=_;*w0L5p<ktQ6w9WedKNDi?m!oz#lLs@s_6cCyrAmO2heiQG-BN_<5P(GrAfjo('
        '0(=~q6J2QPpMutFF9CRpt$CPn=A5IbQ6D(atrrl{Z&1Y#9d6@Sb0bZgs!kD!Uil<BOSyc`9+%6^RLj1gTZ+pKS^$GUS}S2-x2?o#'
        'nkQytwqY!^!FtQoR8;6@wy?5p!v@Biw_GYv@s0s>)U_ctku*-S2*p9v6c!+cOT4pRp}sh`L;hHK4dmJ=x+JQ4nPL(zD?C8j;<PMF'
        'MzJdQ1SBUG3n(e4617sHp+KmclEPRP8|rAj(R>py8yIrPa>42Uh%p~2Sq769fktM)Q&UhWjL0<{QL1=PZYXa$N%5l@VJWJ$w5fBa'
        'STMq5j%B=iOkES&BaBUrCCfq%1Fg3!M1*FhfmO4mX5y0B7=r}HHE|CohP29&e3ZM~!z8fHQv$U`EL|}oe6z4JHztwCIkx+*6xH5I'
        'XPPcxW6;R)-6bq(R<v0Geqh%Kuq5YoW+=6B%UrT~L&)C++g^R$P-4)e7v`SQz}}#0Qphv7H$3;TBRlf%073wO9tcZ)@r!q{CzK3a'
        'L5PbY&n5+#Jcxq*UXDPvVID0nNSW}<T)72)u_zYAbMG@$k8U#ZV5%9O5dlFtEgpP}exMpl0HrBx0((B^>NIzYOw@F5bd%YaJm<m<'
        '`hp}q2s^R>PC#^orrg69iKZ}$_A?l~Qb!&UOtYwC?oeF7o@Af`5KGh+9)f0UNMjW1J-%NbZb}9XN1I3r#UM%@(U=O~@hZcs+i@>3'
        'L<&f&$pii^DBI7u!8G7omBr%oc)-M|k9-C!%?wLWA$6)yQo05W4C~M0jQ%G`xX3SX66K(#t`YDrKp;>+l8G21)T0~Hhm2T4m)WOZ'
        's@d1Ir~iAL%VW7KpC85VFVqKFka+72`e^pko&Pzx&R3nT@3Z6Btmxt6ZPh^M=`de*qpv3D4`fbTYB^m=cp;G_6#;<6bJ{$b@QL?g'
        '0YX7-H1#2IWAKL8V?ba49nWUM4V|lc988A?LyRgFi^k1ON+_a#ObQQS2nXVvmtT^m%d1kYr^?#TQj6M-15csUGPH)VilKzDcHA&#'
        ');>mP1!C|Pjb~kxrS|C0Mu8UfCB|AJa&WAyD8x6y4SZ?b(A*YifFHuFZE6F$b-Wl3cnyM#%Z48)1r>|;2Ut*&e7VavW47fWgxPk{'
        'xJ3p8cr7u<Wjxpqh>hMX#~FU`RhWD@F+zllAb84Bl%*dnntvC3{>z#7bv!iq-rhnUroCz<w^%sU%(pRq;;F4VwYM!(+oIIdT4}pw'
        ')2qExS%yV)+1^i=K4-zl2U>EN-j@d|CUwm-S59NpJj_zEM&F@*W_`(qo}AObd3$u%DZe#>PK|}Tg+2O5!6@TXIhjG3lz_C4M+Z6O'
        'n4Chnu>QT|-s5WD1cJ#titEL6I=&$GkBN&6>DJ#R@p#VRZg=q>R4JY_H%jKRw8tdJ8<gGEGcJ*I>20?Q3!_7%%bL+~5zOXrAeDKI'
        'o{TQ&00=q45!3rSdHSjt9G?rz@>p-jjpT70#-2+vAvF6%<yq|h=`JDOoB=QVc(;svoRxhLJ&aD^A%-+%6$}CqK@SW-C_qYbh`L>^'
        'D(GQ>EpeA>e5Q?QQ`pXRJ(pp=dpTRmV=+|&&Xg7E{u%|6!@&~>k9!-=`Ed3b#v!FE-p_;C`-suc2l>PWWkoZrhn1ADxWIs`2v-Gp'
        'NQ;ljZtv)r2mtQL0{Ns!AOX=44#81E0NT82pSk`Be;3_Py~RwBPlfKMU_0`BNL~DWTdjsX$XNJV1us5ypCj%!HKy~g&`yX!<01gj'
        'JqioyP*Wpe05QEZK^!KqAOZwKt)Uh}mIX+IB*Q)n?9?>A@*DwWUJYOX75udQ&qEE~JhDm1p{XtH?ej@kLB=7%AYl}cBoiYQ6&TyJ'
        '(Ii3`W-__ymZK6&ZwFC2^&T#@rO6X7TcN{S)0W&EbY}IM6HA*+!$`KdEzKcZb+<CpU9K9jA~CcE(n>qOH^ttQdM|*(FW~Nl(Y&*V'
        'SxsBdsky<U*`FXJ@N>&ZcajZK*ePF`AQ&NxSnVW}mdYs<G`A)T;qn<Z1yzi3)O0i23d=hd*@$?SiDGK?cnNHNs`pA6w59>=`_I0('
        'o-OaXeEWuC`6IAFe1M5U6dr~FWhF&Q5U?f{RzwN}X+q~GYW<!eMkYCCbDa5Am#W7WBlWaWa^gi~AW_hZZH#R}MA$Xw@wlxOo!aBb'
        'oY*>nivp!WAjj4!01^)ZRiiPX(UZzEgV1Uu@{`$pw&$Q>XqAmA^bET&qF8+=;4Oh7prBEs?UYja2$)-gq*H6hFrlX021F=DLHqdR'
        'WK<?0ap8OnUOgkC6rccIXa;;d#59i=^myV}<?wm}&8mZ;hTfgaCk2e`Y|HLFuZ6UL^k4uLn8Q5SHZkrF6J<lGfTgNrjI^;i#Uen<'
        'd#Q3bf=uZFf+T=GA{G;wWnz$)&|wG!f~7^Z8f+C~(a?|_*Kk0n6=}q{R-~4}BmoY>R<hGW=Y-3)^~lqLjim@Q(3Z2f<)YY;Q^QvZ'
        'nj+}~-4@2NOzo;i2TgHm6E&fQ8)X!7?N2+wHd44JZ6Jkc0?8ggsX(zL^D1FHs-bdA5X(livc|YB%N&+2n5A%W12+b>gtyu;7%|~x'
        '1cZu>6GYx6mJCAzB|=I>NE}vJbTR><B0$9;FgB^@Z1HGFE_H>}z>QRr1h%_53!2@(pSSOOUih)Octc_4?>;>K-qk+C!r4zm;>iw='
        '3@lKdJ;!Z6#M)lV&lveSk&=6-M{`l3cBTqZ>O?Ek=8Y!hr_;JHBZ>Q}&sv8_-4P$t5NBx?cFVCOB$No766#UIqa!@`G0FxL3tLw9'
        '1Lw#W(dl7g-3=v!w2B506kaSVf_WL77bpREB${A>+vA0gKbR_B?*?l1PehdJSedNn6Nl7x-U927%3v><P5R2I6}f?kii2ltP$HvU'
        '1(HBZiYRMeHJU`|aT#1Cr?-X6U7U|UTe_>Ma=7a?L2q$E6Lx}B{U}@c5~)tZO1|*)sINYFf-Zv<5LV(M*ut$!4wjD+`Gu)pWfdEH'
        '{hc7@_#1z(bAR$EQCy~8N8Y&|Rse(A!~i%V4sld<oJs^kb^!cjR4OVOPvi344>N`^5Jbm86B~Xu8B6TA(rF`jh+1QGjuSwx6%@N*'
        'aDSe`T&e{~h}M`IC<|=m6)<>D8*jI-925XcXaJQUATO!uP;xc??VlgT@95L-+t{FO!56{iQQ&;eyElbg>79=mT%r2Rgv;}r#jlT>'
        'tzeaJ)Cf@pOY8u!nyn$Bt0yuF+#fTJzHZrXGBG~&mt;mW$Dh*6^U#6;V`B^ZfD)7?00n1HwAQn8A(csm{^jqu7!^4J(heV}TydBP'
        'VG!-=YP>R$_jf{E8$9+zKmfOPEr1J&vZc+(0aj3S<XqCezly$PVn7EYQSm+%5FB9;$*p-yvRVAvo%=z3h$XR0z>t-|k%zLc!9@7C'
        '%2q&A%gda;eUR<of(Iffud2s??Y#+yymM$lOoq&$N2z4h*MXhg@Q$+DFk!SxplNSo%4jhzAG)H7CJuS!q8Suj>qjVp!Sf?0VV8S&'
        'a*UNS@~u_r+p!PQB9u8xxyin_c1<RazILij1BCr$?$K&j)0nPZp)dhR^U?Vfv2g9k7|qc?L1vn<Vxt@O!lB7Uq@+ynqCK}H^OMZR'
        'pab<TJ@ke;c0c&AN(%@hLgqo;w6OvRo{{SOlx#shtq4)fFi9_isVVjHW#qY3%bj1$Skw1_<V5uo92DR%EOO}#Qo3>=$!2oAH)zy?'
        'K;+)n^sMT*pao-!EOFIq@8oR%TZXQ&@(L^B^(LAE>`|jJdV4Iu<`!0BLy90G(}CX1mQ=wG{gbw#`SuuSjett|8Z?}QwAjuvGQsr#'
        '2aB{q*%8&hK+V-_@(+lrWW>RbTH)LEI9n+?%oIi=i`VGw@lJOGy655_GhYAZUpChZHzM&ZPvg6K*glUM&9-n`v#HGxl%!p&-)n)i'
        'wS=+=q}<qEYq)nzB8creg>|;Lfe4>La{^*j5Hwv<Hmd}|9I7u|<ZM&KK2xr(QWLTZo#B-=R~Cr~O{m-tOuCCI_|2nM#f?dET~Eei'
        'wfhR5&l6_1JKXd~cE||d=ej)##)q;yaP_*0r`Kj<R&dX7<R0&jK&aq)??IzNVpj4!FEdK<l6cG6WDJJEH44@CP*gbOs5|~P+GJ3x'
        'Wuq>Em#<$HV)EM+^86$@@>MU6i=o=@?s01@I+iyg2ZryQ(+561fk1_ax43DKq{SPy=i1&`RFtSeqF-MFJ%<S_=FuxYf<@M5G<c9)'
        '@^8|DB*5{}7Vn)(i5ZAr9by~ufs~C$k&M$nmVC-X%8UvM1@Q^@Gf`hVqUncD)wa~e3~`q9jF+QvZ&=2&9qB^B6P`{4%FMfT6U4*v'
        '2CsO+f;6E;l{CgJ&tBdc_XeLMv9>idxB-owS98i~;S8g0oGE(a0z&PWnu_+ke^07_yg-BylR`Ag%#j(R`+kK5h!s5>nBqX7Mq{U('
        'xWUM+W|jA%QZi4UVB5~uU1V!BD7BZpM>^h4Cui+sudyH?1lQw89sBq?UA^zHiFu{Mc{*QtlFAgXCtRn+svosTQqdU&0Yw2y%7tnl'
        'G4QwOkkTj&MO0*q0pr<bML__t(3-Tk_uV<jK)~V*7i-CQGq+1CB$Tn0StwhO$2p-$8F{>-clX;i!?%NEDeboide<Hrqow#t7iK;s'
        'IOZ|Pff;csi$XPd9Shabf&>*;u;q-h^|O^&j}I^{l6~SrIaQpT{1Pr1$ofipQI^*4$1R)Ro?3jvBBGe--B1H?Cn4GER8L-V8Zpuu'
        'nZy>a0*%PO*Ov86|FF_m;3%a`lt2KD!f>La^I%5w0zkn5#SnB2c*o}@AW$BKASBg~C{hHjZ!L&oFr_LZn|?8ysIo-atoHt`5)EVG'
        '$!Iq0q&HD4y8=$fdC1w#b5NW`<mu(&k7NJ<0Ki}&2xAQR$O916L+O0k+Sv=8jGc{Zs!s0quyyboRjj%of);LU0F)6B0pz6^1RJZf'
        'W%RN2_$BQj<k_AaX1j&UsX!=jLjeS$mn26?<!&ya3OhP5pGCIjI4VD4tvQl$4aJ!)qJYi7f&)QI=Wf-o_wbXa0>2j^M1!oXx7<SN'
        'oF24#LzS$2IV=uZO9@YLSr+k>O~L(D8~&bg3YBN(8%2{ZjPBRoyZLb?FAqSK8hs43Ic^4wgxxyA*<4s<ntD+q1yoXHCA%tI(#!%3'
        '7K3<XvKearlyuVktD2ZZ!0@43lGB(uVualm>EfZVG4qw*LJ0>KjK=F*HRg#^4ML@d<FN?HCmQ)id4tMDCu&m=DIkCgM|h+{0SG=S'
        'DKs0tzI!t>E9EtlC@ES$glYyr08^Qe0anYCEp0qL*R7iLPtZFotNt=>Zo$i+N?iXEYOh3*$muRv@wMPz2=i_9dwB(}8&}R=8VThh'
        '9ex%ex4JN>Eeql~BU>)ONZqD?vgYeH8Cq*fL=(uQ1QG~Bh+!g|kOH6r?ZpvWz%LO63&R-*1OlWcBr%EQ%#c0nAq^@RhShT80uo?>'
        '@EBqm7)c7igi3&^B8m)%2r>xX#G=uVSV%W62MriNCXkh=KnPTU1qUo7#waY11qm^b^s`wBD9C7b!UifpF&9W;iKGGrNFya-0Z1ZN'
        'O*N3mObiWDX+4^2RHzUDSs)iws4N0wF#@0pDK^bz(n7GrlSy<~V=D=Q>V~+vtF**ZV>E`HD_DswvSqlE+X-0~Rz;8$E>dZRnB@&3'
        'f|!z|s8$*TMjA<tVWc`;<c88>VojzpD5UnRDZN~RtzlCTtQQznWW>ZPf&#-5{WX=Ec9odzIwvSa3{7suEvMdG&1A$XNy1}|bxKB-'
        '6|6GS<pmc6B}j}oZdx%(Z3?!wlCaVUg$x=Bu|Z;6iBhtAl-mukIy>O7`rBA-791sH-KsjU#-&9nEF7yiXsI!k6I95EJEf8uQ44H}'
        'D%DLStjlPIk}Vuc$y&*zEudkAF79QMOccy%QV&gJ(&~{`W=aUbR76)PEdB)wgOpl=$rfJ~#bCy9tjSqWEhySOC}JoJ0~jfJvKYfo'
        'h7ogFf{P-9mIX{qN~wd0QrRX_lM<w>ZDNp0SOh9bA&h}=p-^(de11`8eNJMA*)%xgD+Lh-*i@{ngTr8|rfSb>?IyKA+bt-iwzH#h'
        'f~c@5Y>3*@6t-!TFuj=r2OS_|2*r#hT4D-CD56dycunLK+l(;`Oc^$q>AEd+goK(D1jj>+qY8s_2??f51x1djiHub%iHsL8)&Y;='
        'nTe!!TH;n+x-{$Exal;>MND#A6Rx$Wj;m?{iyLz(3{<Qd)L^ARsIsMHWio~^oNC30%_J5=x<eU?iIf&*QPrXy9pPdssMLWYti)o;'
        '=txLWfv5;pO$;l;Mj9H(A}Ci(gmAK5S)|e$NMjU>JO~H6FuxFr0F?n16p=s#A72CoS|E#73ImIZw^))t3|5E(cZw^5iVjdy)IlmL'
        'JZK7?#8E=f`iQAednhQX?nM(^ML=}K1v_a`j8Pc;-*GU@Z72pX7eIDgcOXzO4S)lKssRicHDbO?5N_#x*suF*=e7^s>kmf4TB}H*'
        'RPUIf4L)X;^Y!+9lAb5rJO>*Ct)<DEF?Yk`NNNhdR6(#&e?u(0mcy6boY|$Jw!E}Ucg#<pGs58m^1I7M|Co(@F^#g?xw+{GLi3Tz'
        '@zYd3Tp#wG?nw~0!rcze;EAB+$`?Ord2(7XG-8|ozxG8B<)iLL<DIwIJO?{A{)XPCaiN4qtGaJHynO??JB$FoMUN`?3#%)5efrKV'
        'ZUz3Y7XIgF$l`QRz}|VmnCa}f-CD<8vL-_iF4)8dT(bq2m+56uLrqI|9RKB<cLRUare8;9;qRGfp$8GTLYa8SE|>6WA!c~!H$j^5'
        '61ls2zf1W~%hnrGuK!6~R}>V+qcSAl*%9bV>y$G52v9b1l@7L%u`*FjM*1v<0}EGEz*%(_>wgd_g%}6DG~3dK81+(!L=CGeWRx(*'
        'F$`cbki`F;`Rd!KnA@FaYu`Hgyi%Ouaa`c(byh$#V8oZZw<pFsA<QIEhf@)%=A4tLn3~eB`qrJN7ov`OIeIk)JNWZFmF?=a_o|P!'
        '{nHh%<(jJp809VAMX~S5`>d=i@nx~{X?A+)I|m$I<jv^YYpY?;h70HuX<kk-2_PLlw0>=sS~)h}-!?Q#@6l9xEH|eFRS#uCuwzDh'
        '^bF2)<2L7tG}C(dcAgd+ezHwHKJhA4cYOqIS=}k;9K-M_=I-|%%gCV;QHINw<mP<Fnj$rbIx@USx4dOXo&zAqH1~rq)5pE`{b}!4'
        'yFNfHNY@FwZol%F{OXI7U$@GWW$do&Er(j{9)z52-{E)HL1{?wZ4qSau1lrss&<w7wMA`YDM~skCxf}s{Jeh5e$(#R+0#sTv5WIK'
        '|8+!#y}zqdSyq0=+Tu@@hlt8wY#?6z1PbnC;R1gwQ?<4Z_cyZ{`o~O_;PcG?$qerWpKUoD-e-67c#rRn#M7DFHk<T)KYiY_Z@<vi'
        'r9#1yB!n;$A1W=tF?Cv66jv~;s-?*fqxM#8Nd*QlBLrkcQV<dl7A%YWQ7XhmVzLSE*;Qi^MEA_3k_X{Jm=OVgPJ;GAnbE5EzeQdO'
        'kz3UQ6$PK>@cAq<Y-xXz=be&LMhbE<YO5kfu(90ciZPyDC{T&fqY;-jwgHIgt-K0uN-1<psR`atnJi9Y@ayiC>1TPpVZ*p182tE='
        'Vk984OA&-fu!t-{Py!xMD<CQ%JcdOPfh8u#q~|o#$9=zQ{fw6@x#%-JU;W!>@;i9%`SrESf-9Opd2DUQ&*-GJ%EN&;x0%L~VQIR)'
        'o^EH_jzvKG$bW*&miIaDMRP|*Pc?Aa^h5Oduvz<i--JkduFr2<H$8p*{~uvX`h3$o)JSE1{gNt~+XWkzVhsb>>-C3!BcQI6RgE(i'
        'k&B5`Wi47NMMp6CU3})`sG$@c-Ln+-mYOUdy=)YOlAtKC6mr3JEe$2hHH@khgd`&nz=mKIlyQ15^Kaes6`FqY0f`^!37WVc-nWhK'
        '<z1I~Anw22fFA^#@^L2L9l&Lgrfh48<3tYO)}_|b{i5lH+t*KPKD_p@8|gyAmM#(rL6LxfUQvj@v_^=a^6J1t;-Ua0h;(@)hKelc'
        'Ff>9=`=3rzzw*E5-*=wk_MS{SD3yZ(3;<&o${3N7u3HjmUh^a1)i(&n;26XSY^P7%LEXk@qN=5-|I<A!3?aGm3;w$>XjU-?A+01q'
        'VsS8_7z66^_CB@JAJRUuAOQj51#jOiFgGm400QiUR0PW~R1&m6RSjT@2P{+0)gm+CJf_OK^xc;n?C1)c`UlN*zRiTUQ{C2meXU@M'
        'Jg~u&9AQ{tQ|UfC`CNVrbVO6EfbYmfwAu$*vLUgtQ7<P|K6+)tUQQ$2kX0Wo7Dd7tfOKFKYmRf^d^+@=4n@3WY~F_SBPxPaFzunO'
        'IR~%xH%#YKS}XvI|BWwymZ!(G5f^E%<L7_Xtzf&o6OU+ocLAs({V%Drv#H!Xy36KhcH^&aR{gK6=m!(QAhA?MNi2n7zV5so^tB0m'
        'RKL6WzVk=yJv_<Y-s*bifYvFy^*v2HrJh7MVbOuB<ibuqwZ{+5_jLB}?UR7gK5l&1XJ@7pW{7c>hiw-KlvW48Vacx!E=1>$oAlX<'
        '*?_zrx3Q1G9cc`U1Y%yIa}JeA=R?lx?fda_#@CJ8QOuJx*;850^}iJ%;AS;Y@n;#+pywGS%5v^QUK#};5P6o*PdLtaHk`12Q^}k3'
        'amV9yyQys^y%=fHf;V55+&tk6=et2`0l#3~f~p>700i|(`UIi)``@0Z9>GD2J!c`c?knSFnUTiM$9Lx_H()!FJv1G#(8Poc;Zj0E'
        'iyf2=tJCSb+5l9xRBgjtcp#{DFhy>{Ma17JEg32}#1!0uFZRGqoSFm$$`2ceD^XpoxW{;^jY$D0i7yKx%{}If=DejXf%17VA9Y9&'
        '<2UIZPWo_fd`Qmdc4aryr%sxSzZKSfR^c<aJG+J#CCLpj(GV{R)7)D)7xBGif!-vDu5iy#WC~z*HwL+7A*L835HW<J1!f?KvQ`ox'
        '$sypiK~G(PRDy)@b8Z+ni{prScTKS2A?HE)Y{Oy`rGQ)(9pxGmFco1k0K%}5XDL)zA}UQa5Q5J1gi?Gv3z8HxS0ZIXSutW5Imyp#'
        '&Fg<%`MPxaFI%CGSo1r4KYHz9r>@y^RwQ-h1a~Z)>L@J}ixSZL2;YWLstO^Z4F?T3AZHfv4Oviyp#Mdl2b1Kk;9?J31FJFN+6Pq9'
        'O{aSd1n}R{VGXls>b?#vAs~nW16!d2cv&RU1d13TgF2^VHk_m?u*5k<Bt6co1ESK&I6`!BF`T8y&EQOASZlvAk(Ddq;+oMzmcfQ`'
        'aAb=XA{z%8)#&n^2&@oMKvCj>P*^ULY}Tpu2y(-i$)=!;wuUbHVO2A9@3u`a?BA8Mm3G6HU=K?RHG*CvD6Fi`O>aftizM$EhOWvQ'
        'z%+$d5~0g3P2{ndti%noXlXh;0?GCcC}3?L1)TKb4Q{?GzaPY5r@ii+CGLBW>)gt)(sUU)k1Pd(lb1VYVOW+jLX{ef+-!(KGkw2P'
        '?ueA6L<uHjVd4H8HbG$U2!(W*23*k8cD&50YgB3k6l5QFa?U)B+|So;H;s~KH>KZkq1{GxHgyx4U@*hfwhSCn5FOQ!m7__o+8^h&'
        '-%lBm;H;(iwHB##dGpaAZN<;JYL=ihfz|OVq$^LiBVwhN#acpv==pA2D}w=$#3cwZ=t~7d7{c^|0d%60eycZHqb4WEv-;|aMBw<P'
        'Lhq=7F&oJiEUHmRI=K@qnP>vk$v%+}k;zE0PfnYC-hn$#8oumg3_c3wjZrfu3?6)I8Zm%hMGQlPB9A%SyL(QrL4Yam+Y#Gzo)kOS'
        'YpW|OH=9EQibMXa?_|e@6ceQYu;{?isvXT?t(k=dB4|#Q&Ka~Z5jPPYSYOs#5a)JaM~1{fNQRv=2*CSQ0<y6}U#4_!lZ3`e!wwQ>'
        'Toe{}YDx?iD<HBHngz=a{wdKnsvNjLT=_Mrb@PrU)zfm<62#>$^+zedhl9(zE18tpo!BYe<-Zak)fg<|n9PH;J0_z$n0(Hu;b_Zf'
        'atttWF(J*U;&)rTu-@b>+I4PM-ds7Se(BNWF;j+Z4vdpE4Kie65kv)v&WcQ)n+vuEw?bC3QJNEt)8f$T>^9Klm0qS@Xsk_Hc~$V{'
        '8)3^OOoLbyWlNMi9n|Q`fNQ1V9MBk)QDlk0%7MbDW$5%7%wmT>8NtU*#SBA^HH=JVlOSo8iphJk4u(VKjG8=Pu{0StVe*+J2UIQA'
        'LoLGH;Ya2uSanXhPGOWXHCZrbFr!1Z`Wxt+0fQt&V-&n%WA~2xHk}i&hX`$!34rqGW&`0J!X4f$cPBYEom|SW>YeX4hPP;k9ZS`h'
        'DWu`Bz4@;1m&2-cKz!l2=TaW08Ra!A)?UaICX5d`u8JU51dmd(F`*O!h=B=IQAN*#=mvDbZtwlQU1))|uf~THYINmOn@`ga+%plv'
        'HDeOE-xswrf^pcr+#>>1s*yY}?jAlje<;<gqiXmuU?k~$j?&5IINH3;u4kNvkB<Y>6jg*L!ivHLV%R6oAY%aogo`wnB^EOhEQ3)!'
        'f*9)4g!3%U72RNkM3D)Z-S!s%ye<Svip;V!VGXdF*3+5pk{#R=Og6_Wv!Qpb%`hQVk}OdW=!97zP!=o^vZBi&QYtECFBcd_bWe2{'
        'wurWrR8U5HmZ+k*$W&FdmNFGe3qq*DWhH2qmZcOeD6CXsF=)|!CZ;C1&vV`Iec9mOZnbla&f>PTs*zQw+M+R9$|}S`ZA3~mODs_('
        'v{Xv1QM9eKV2Gm;YAvx5qT5(3ZLL(LRZ3fIP@-B5wkd726WHkX+S(Z&*^}L(mz3}03FBiBSStp3SW3nWH>b;@x&y{%cDC_{6*%De'
        '?<MWS(xQ1iQD}-P5NLzXbT+yKgraC{4f-h5j%g`xiWvuyp`#*Zv~i-?qlp`dMDc2?@mxw?PI$F|ns1DOpynqoW<GRxae*G=TBnK*'
        '8(qj3jApewg<0>HJ=+6Ufr#gn<IW}cAz)&g^wa~L8az)EXt|k|Az+-!B`(Y+c`!vnj0U&gmcIFf&s;g2q8i6Jo*>I0K{&>puZ4%J'
        'U=)E_e!W^%#70!Fom})%Z8rG^2H!Grm?SmQliX^s5ltc4&o#%}bnArSlPOalpW^9Z*@waRl<33O<CX%O9;h({%=TTmFk(Z?<m%{#'
        'p0JO&=f&8Z9zHKQfLEokWJtZ~Ix{>)D>xIcOJD}{JD6h<Dg-%|rh-Z`ZWq)olrIxq+-1};NT;I%$46Y*Brr8Vy<&r>gAI|s?QDw('
        'SrQx-AaT2@xKW)v5pJUFJt6L%`wjU#RNpj4r~Dbgspm3J4{Gk$YOL}#j??M$6%4dCJMz=X{u?I7Z6`e0&QSEVVea&ChS2h`&*pd!'
        'Q^}*FUfuhqC%?T^>}v<6r1UZs>X)Y<mDHKf89q{!;X1vr<E{9{a^oj}-f`W(O*^-E6>>{iUWv}O;EC@$Q;95rNF6utz2)|-;wd{J'
        ';9wRLrKk+rph#pYl>oIx5M<<_BGdvx3s5Mv3^aj3xTt}8=PG4JhkojJp{%6&Czs9L&Ujhj<DojBcr(6hrumx*B-p)fcsw^;7M2#o'
        'hvbui3H@i-CgUK91qFmO&nKGo?(N5I_%i2S9eB5~QD;6qX8LbBb4@aAgm>%eoN=?E>G6_qbnbFNPQOq2&NV&j<mQ)FK|?8LMD3Hg'
        'rjLQ6bAB7)$yBuR<oK^)u6tbW@D988$7YJWJwVD$@o`nule7^QOQK~xO=n9u-fK(^Sm6voTNkU=f$?;Hv_l=4S=xYi|7S^|4s>Zp'
        'bqj2N)rE&oTQUcUq9U*~(LZPTice#^9og~BDzi*GoPuqZ-zse#6=&%E?E@7&=}4Yf&X$vu(n5%`bzFp~?ev)srFi3mCyDrF!m2Pn'
        '-0_}Xw^2`tW$kBj9t1pM8($6Ka*A-D*ktUw`3yfkhPvH+CF>Klp|s&s;-^MN79ZU{fG_`E^;S<M9mu*Nb5vbhPLn89+3uO9UZ45R'
        'bMtEhZ+3%;9MX7yHD`(DCg01?5P09x3<8Lv3NaBu0x~75s_V9!ZxD-}9M3~>GmLcG``zR-z}5|?H0fX7$>B0t-(6GB21VOG=PNy)'
        'y^265m|+Q6`x7R+0`W#*QI?1h^0H#^41-&HJT*c8or)E^j*Qz0*z;N=H%iL65xQ5XRPGBL*0~fxl(=LViy#UJU=0|~*A3<2st^DJ'
        '5!vt<Tc9rY46*xsY}liq8wrM0UWp8ni#-A!hX9^===gZTo}Icn<{7R&H+hPZXk_i(WSUP>?Fo@fnMd4wOP`JTf1&mCdgA!(2ozFF'
        'VQGk~s?~0e*sYX5+j8bF?r60Qq@FDZ0T6ZsAf_lvSnT(vM*@jl3lc?hRF`j+d^K!$vH*yrpr9i9r6M=$@)W^=D$WFOsnykE(xD#X'
        'a}9cT6A)fmF+#6DQ&w?WY-Q*8zUukesV9;ZSEXiU6->ng6jDt&QVG5}DjXG1ylD=?7}&mxw~t@)ls1Q2ThjA(yno1d+#T<`_#TtP'
        '^nc;n_1$vtLP^Y{k1ZOoUI}<wM1-Xa=2?tb2!e|dkE=q6j73H&iU6W90YMaEilXm%ilQolF+>(Hh{aecv0$K#1~Ci<F#yLNLITkn'
        '^y^0hYOk4B-Qji~dwKc}B%`lGM_*sTng0Fjfn~HWFZJSd5HWHd24egDIsDyL;;*TFII(-p?;nDbo(W&~CH9LU+y2{PKH99Z@h=!!'
        '5LrMuzth<lPfS!6G0}sBEH%_TE*=iE$lQ4S?qztnwLYK%mjj(X-v^0+a3l~iDwa&1CQ;Jm?sfeJYj~5D(FQvFo_|rZTzGmLZ0E=N'
        'bzQt0uZN=#ci?%(h)%)+5Ge{|GK(Oo0Am=(2<|5Ru5slz0W<6}l(zS*=ls4G_U3kbnI3(1{wq6+HB#pd+~NAaiso_J?ve)=dP@79'
        'A6{buZuSA759{h5xWKlYsKWX+e}0k4{~(f5t2=A{D5wW8N88)|VBx_Jx-Fn+Eg=X-l^+GbcP2^}0U0-K$*VOfwDoX$;uf7c#6|DT'
        'B58Cp>uBoNwb;Ed<Cf#{{5lDaNFxRT3^GhIg<DP9EN)_{GJZL+b!aG}f||BNX7|0jpLS)<E;iPxNXoxq|6ir_A9ZHxKA8dNdd=^@'
        '@b&w(yYy)9kP__d*TeKbJfST4f0@6h+Vz0ifCfG15?;9~G7SbeeaO3>CwgZ0g-e|_tEiom4fukwxo8|@ej=Yy(~2dVyoGFYbD3-F'
        'pDQJVCTKVohT-j@Vqif-%zF|$ngW*(e5aUy#M4iAYRtWkD#oq7jl^S_p=^{XI=rIH86<4=(-V`(X8uE&$<@dDw1VrM*o2tF$;t0|'
        'D)}<ohmIU-+x5s*f-cVw0JAE)<vRZU+w3J0?_%%(g4}OmX<*6I6m@h^amVE#uU`bD0(z&Z`L$Xa-ZFM$N(JE#A2^GK4pkt4S4)c$'
        '!wkuYKxoWRAi(2d@?NDn{GN?>o8+BP0uq22C)M8Z=d77|g11fk;T=cGzxQnGVtz3@4Q0-)v;d%2?8rWy2F%y$pb<fjF9-?{KRJ_*'
        '42X6+v_zit4!n29gr|bu^`*O@>yT}$uDA!HL|1MBR)?ke3MC+fMF1W!xS`(DKII)*{~uisp0i$7i(S;fXkU1czOQ9A)Q`&k&kiqc'
        'mgj#F|G#G~-cK-2mTiA$_JREMRyB82a1dh(jHfU8m0QuZ#NtTU`FY=;Qa4-VhsV%A;X6fn82h<~UTv6^IQ^{-9G4H!^Wh1X$p4db'
        'c;lGfPiHIqem^VRlHd>uc8~+v&~Xd=pIiC6eeS_+I=SsTKPdGLihu+#0|LFNw6t8=nxH4_0b0BYEM<%f)cS$}Y*Mz{QJT;|yyy8*'
        'T0=YE++4Cf6yR^1`#ORttAqs|ttlkbu@}{xL_~$oA=)r)bi^rSsc4lvv{qCT<pj#?sbPgA^-Uzgdg!quQ|V~q*e4Ysu-Q7|=TZz&'
        'Tiq>(r5y8H>6$tfy>1JjZcdHOJA%g5ixrN5+Zg_cqzm`X68vfFb|Cz*vl=3RL<o2&9(3=*x7v3b(xdaRP!i3<Q@1Tk)216u&*fpn'
        'I_BQi>-A+TvDI6#QJor{VIwKIwJ9ywaCdbtA5*gy*NnrN?yVZMw|(Jza=39@xhb~iCiPT4j4zr}fhA7bgGtfQW~7+nG=chXx?PhT'
        'J4R^Ttsk%3ueL!2>*r<p)*Uy9a1cy2Vf<Ug<@8aD)!$9?OZNG84LInPLCI9M>lf=0Mp7b1APoTfl@nkei&6xL!gd~NPoc~2Z<WXc'
        '=%LVx;T7jZAVZ}9`nV(rKoFh~h{_rME;}N*jSsoGIWy2+^RAqopRP$!JfenB7FtzNS?D}YTl;-zMMYFpM}J2WWW-TeEq8|*B~=D0'
        'ilL@Kkbnai3}TDmw-z6b6+Z5_%Gn-1G}jf6dVBA+;_{_f&}Q~|%S!hB?*itVrldN%<-m39imPfrPVmEYN4Zdw)p(?=Vf<PDA+J?('
        'h@wo%9;g4s+>uTcBsuCf0YE}pXgM)KSte6i1$k5;00NSK|NsC0|NH%S!+-z(|EK5wbd!eZrWie7a8^cN?tClZKhOhOUM3l;Ih;X4'
        'H8j-yDd-dQrkG}?nn$8~njVm2O{!rYP{a*A5YW>>=$k@%hDV_`h{W`OJxoIbQ^}J}kwL1Sl=4qgWgbzdr~m)}0BC3c0000005kvq'
        '00007sp<d#(?TYZsWbyXX`?^@XblZC0000D000000009(0000$X`>0Ih5~7z$)hGCBLZNCjWlQ&hK(|5lR(j<5MpS^(?DndGz}P<'
        'G#Cv%NQ!z>^+we6nlcRl13&-`000000002U0MGy$Gy$Lh0RL6tOe!;zTqG1E@l+DtFl%j9=H*K9b~RNtfCbWu8o4D|cXR_tLJi0S'
        'IgCucN%6iMnzmRs&K=FIrU+N;ES$7S{?bjIk15kvGzH(_GUC$czxXmnsq0kjvMuQC@M-wXo6_v2dG?Df2nRp(yiK7ql9|@00D#z('
        '6Oe(}kgbv}V&U0RgAfToQoxCt3;|M90<=lN5QNc-MT=0B7#Luc;RcBTq;fEz>M#WoBm^l0;4q!o6QDqzgeHr~^HW9u$v8Wx%?K(2'
        'l!Bn(&J3I$keOr9$OJ)KS!HDIg&#||c0ybril{<K37CVj*o7?_>z%bL3F9duJIw9|;n=W5Fo2Vycevyar$IWMn>_&4(OzLBP0T_x'
        '*?r_+;y`@`qz(v0d7bG}*?InS5Mu>$2*8Te|LRI&L5f?FS;k<aNb%$yM^7DOt<`4vr&ja{#f~>D!XmOvl09KMb_ERAtHTI`+Q9Xo'
        ')_fz96Tl^&cRBCA?EB6X`%6|gD`a)6;dYSQ{5t!%eEECHDI>#%V>|tmL<iSG@+5^fvOBAQhyr;Zbh&Mohzphh5Ngi+?ZWvKxscBh'
        '>2k+miouiFx{MR2E8v_NKxT1O^gb|(#Ek6N5~I7V{BJ0dOALj}3tG}nIzqu)9-K_|B#HwQx^X(DrpV?BBd}COEDDbVgi?7$6$m!_'
        'HbHy9Dq5zgX%<fOAw5IDJY<THnOjjrRRtj_VC=-mW_20d4Ll=CX$;UuF7E6BQiOm_ut`&-L!k<au<ko07KqjAY2z7X9obPCSu8S_'
        '`h4rGlsr4C3MjL%P8{J?j11IwuT@)gcXg<}!ARE<K?s@C&aD%wLPg@njf{%>PwT0Qv$w){s==?!GyrA<4OAoz@It)oZ7dT2&VYxC'
        '2qtJynb!d@YZyf05THVUds|Q(4G6f9unq?*I4BA=pe#%l0+yzj6|5ppMk@0Mt2_gXqY5q5JdsH?6pAT7)z-6v6llH0RKZ}w6)bxL'
        'h?#`ymGVI1lZI?q(S_9talVj6rC@~4RUC*i&g)8{Kzbz86eND}vxI}FhyY^{hzUm4RH~KJ(}_8nYof|ES(hrzQh;!kn<jLm1O6`L'
        'ig2MI3i7Bx'
    ),
    (
        'ShooterGame/Content/Mods/3461528683/_Buffs/Buff_StructuresPlus_OmniTool.uasset',
        '2753f2be049ae9a9a0859244b5b107c837a2ddea8d20d00d7f5495d186681cdf',
        'f05948c53bf9dd62a1021618166ffd1c52839b6c0d09284ce2ac0f223a73df01',
        'LQ_OZMn*I+-30&u0000095es`00000d?x|`00000LRx4!F+o`-Q(4V*Mv(vr(*OVe|NsC0|NsB@|KI=r|KGp==QrQ_;%#mId-eX@'
        '&%UnE1W*Ik7ytlLq3Rk98Z-vd001-q000002ATi>XaLXv14e)V&;S}5000000E%R34FY<Y0&P<oWXUpSO%n`6XvvyGXeXq}=#4WZ'
        'G(AR7QKLWrG{|TSfuH~ehJXM700IC228{p!Vj3C^8UO$RrhsH*X^<KWh6o0L13(P`13<_C&;S4ifW!a*4H^Id#56P-GynhtO#sNq'
        '(;ze%3=j<f27np>27!<Ppa1|30fS6Q2@_GZG}F==9-sgX7>`f@G#UdS0B8U`Kw=pHG(A9RpaGBo4Ff@@MvP58O_a?e#RQEU3;qOk'
        '3QD;oB2Y$wKB+5d<w0!R#n(?YB3&qi!dyIn+cw`mu_N6hiu#oXt719`O=X1f(XMP8@jH`7z;-Z7AW|UkOPETcNNg6FBSl8$GDRFH'
        'E?&bz+HxI)s%n-`t`<8}cQl8lx|<!EoIb@{8K##yIy^QYd<>_mZft-BN`Qb0nF`{;$##S=@r7N0z@r2OD;2niXJVll0(HO2mjd|K'
        'jcsaZnKJ{$oU(-CtRWX06%XXW()ZV#8CIl^j$i>k=$8^2;mAbK65mm$f)3r_&f^5FRSQ!Ze%PX$vo)Gpd~ESKkF+vmO8;imJLC!s'
        '!09NWn92-MfGAnYETW~wDj+G4C{9^L#QCr>Yt`xFuWKJdQ~AZ{$=0owi)5iv;1GnE1XnogJb{Ugf_Uzn)J3C6p&|pe@e{}<ws+Hx'
        ';yATE@y!IjNO+B1iRMKSr(DujAhG`EDw7H{>Qf)#4$*t5LDCncZtGgToq5k3L8aKRK~o_k5~=h=!O5p=G?dk}?h~TT$KV)xfzz~R'
        '#+mAze2Huuw_LmwDwr&@gtP`A8N&gIY{{7&s>v}-zY%qvrFN1&9!~oszWFK^ORC)eN&78L@{!W`h}kUY*Q%VNA+PZZJnQ!XRWdRo'
        'gSQ$mPG}-m4dBNQkVQ9Ryi&69GFg%I3mlq5CO~~;9?+tU4mPrCc$Z{S^scZx-6jYiL{XOFB0H(Z_Vm27mNj98{Qh>6doV>LpNX00'
        'R5v0(bvv`tC619*IF%S#7v7#`-_k=$jXFebB3PmRS)-xoW-6x&P|q1cEM26?!3iYP>Ome7C#gF*oB#j-2toh@4?I|ORP`^2k@zP7'
        'U}H2@#agCV+C@3&1);Jt@}qbuhgh{;bP*ZQlz;#P02(J-Y&PhNK?nvM1R;*G3vvsHfDs`rK4UNJYBd=RKBn8C8%@E8+sFVw8t%v8'
        '%+(eRE}MY$HI%oAhyYy}06-XzVXvk%z{=bq0FpF2lCT|GLi>2G90MFSLaD*hVpk(SdbiF}%7Bsq9sZkD<LrO0nz3?YL4~aS@$>^7'
        'xPbs7Bf3J+a0CGw`?((eyH{;x5yoO67e<?FdkJ~z#s@C{0^XHXnl;?fwL(}-LZ}ehE*WXz;5t=CMN6h~L*<a9)Se$#c}lFjuRBF('
        '_)JvcwqeLfBMgM=Q-dyOAb1%xC`1Z+4OL<k0hU;10F#tqGNlGWq_#iJQlJK43c1V+DObm(&&*ocR*iZKx~Y-4cv+f1<5R71IkRA6'
        'gV^lh(l{&n+=8esXBKd@U-RSfEDV!nqRp`cNS2He<pX<rF*`vBm;{4^TMX7h(cSE)MO{pij~k@W`%_G|j?0Q-5XcW4+*gK~_o{3d'
        'Cl&3@PCbQwMW=07Zm2c13x`O0=F23qM9LB~TeQrQ2sJ+zT&!Dvt&E_nkx>93V31&g022TLKqLY|B*X$hFia3ZB!WR85=;O|1QKAu'
        'BE7<hi)4|6tRb?3goq_1JDSuCt@T-np>^1UGcB9KHev=1N|iQ@5(#AzNeEVxMoN<^dKm&pq^=~ymnb3;%St2`ffdqRlM+z~!p4w+'
        'lmCmkBAh5lX1b$DfI?bmIWa+5CR14jKqplI3qpVY|NsC0|NsC0|NsC0|NsC0|NsC0|NsC0|NsC0|NsC0;5G1bm>*qiy5Il{THap0'
        'gGV=;?cv$qeH{Qizy`Zz)F~l$Zu#8phEC7`000005`g!|!`|Nr`tW`A&U+p->s>yNdUdyOkO0sC05fyiKKOKb_5c|JY%~A_>zuWp'
        'J|iPfd&eH0gWB_$h(I6&!fBvSKmizN352KOPYB3*nHp%(rcE@Nk*17>fr@OJG#W;prZi}1(q>a8nKEpt`YF9nOr|sjB*~G2HjPa&'
        'Fqp{FgF*o`0WtuCQ%pq73ACrAcvH$p>7?2q^(UsL)cqz2H1?^ssp>r-9;Q!G=>~_XwLGTM1Jv}5sPdaejZGRFG<uIwjZafUO$`qz'
        'q3Rn^>ODuO^q-_^dsGsdAp}aE@=Tgf5T~?iCZ0*^Xl+cI8K}*onq)mey;16EpdP1+8hTAVBibkc(@mr|su~Yd)CPdl%6fnULr0Pt'
        '4Lw630D6Ga)Eat&GJumw5eS(G6!L0iHfcwx<TX5_Lq>*})X)F}K+yFXX!QWd13+lVXaF<@jQ|Y|4FEI^0BNH@Gy$Lh003x_H6})b'
        'APgo(X$DV7^#`Q&21ZX%0QCS5P&8-&4@Aff0MKF{qee|MXfzrFKs`VJ(?Dnq8VxiJG-xtupa_zI37`lvWCDkSN}sBGQ!*xKqx4ht'
        'GLKQ{o~Mv#ZAi?cPbuO?j87=qn^R1K(llgf2dRmXwI8Yg)6xy7Jwqm%X`lzGqeIjIh}xN{qxDZD0sTx*`Sbppg>C0~KSepfys9NC'
        '77%r{D>A@nIp78Q036e`eu<GBO&89QM57?H0&|*DLi&<k&pO%MBspDw^E=O=xz2lv2_K*4I1MAxL??P#2RO(3b67i@HE=uWb7iIv'
        '8C{6~?L1?_p(cMr4^uG6bc~-aG>JBos%rnsau#8xfXS$#n<y|xBMjjM4=nqb4eHOst_+5<w@cW2hE+_*FtOaAt=K<E68s((v^erS'
        'h&d3TjNaO0^sNLLxRZ;<K}pAwO}B?coTt?LS<po^B<#bobWlmcdlV4uO-s<4WXM9ghqe&$kHn{XT&Mb-kavyslF?3g7^@Su;@H$p'
        'RZj0G<0zGx_md?gGtmo>cW4pqO-w+*X0(M;)ntx)3pQ3wGDH#sGT@=)ys}P$Q$qq)VNfI?7jtXTovz)y;**+8;b(NU=m{?n93TNd'
        '&(6Y81%V)}414~=bi$V23xRGk?AeRO-|wCu>82v|rbI2&#Yi$eGainjg@?78LF``7HDyC$U~|`)K&Kogfh6%mXif@90g-7MGF1gH'
        '(f);xhfeoz;ckFvhWuyOo7Ze++6GH<0q{PV&1iEmJLFRrjE`=UI(oPq9oG4E=XszNd?#zNs)CShkwinHISe{}9SNXx#U?z!Fh*Ic'
        'Hf^-w7)pNs-P_b*aB($_eV!Jwarg`Pd8+qjJ(cbrit&1I0tFGU3b__Amc=LmBlyOvleao5ik|yfim_QnYd#x|=H2^_?Mz>a-g$w5'
        '@EIG^TdU6@K}L^KN)$BsJbAX;%~G~Y7cvnUk%I&_^QM`kFJl~=jQZttGlbd0y9-RPdJ3?{m}c2r1{8aL4+Fd7_6gXm=c--m*qDx3'
        'i;D!MU{NkPj#^?3wX9v{6B>=vm-^bCNiha?;{nC;f#9lHEF!?L1gemLN>(@*CjcZcRuO>B5~Jb6wbc6Sz0|*dE~=L^RgiFbJp=Bu'
        '{fA#!n%evl-O(ABm!GE8w>GRYT80o)07d`@V&1BUK%C_zX96W6quT`+uhq)Km4N<NioRb(LyI`$izuVFY?<;W)^?l5hwAZSct8~5'
        'd_~w9g?oaD?ZLP;NEA>pkjtyPoh591he}2=DT<$Mp+2RU&vimgBChMEl6~om_pUam<#xUs?iMy=&1(m7G-RJ%j53BzOy=_mHGxo}'
        '8={71maLc1N(#2N@`M%0WRkBe@-jtNNvuT9Q=-V$(nFP2m|EvOqnjEerO3!pHAAVqBZ{|MNvSw+rpwwiJb*K4?-2r%0;|Jp>|PsN'
        'd}v@qg*9Q8RjIP0pyWlEM;MEpA<KV>E5b4FrYx1i91uCm5nRV7BMDD7I^<v^AjchXZ0tc(F->}yn5ZF{g(6VOn6V>6Tra#eEK=@V'
        '>nRyhf-`e<;XW)amZ>V3Jy%acNR6)ZjjpM+sV~iHs)M5(Get^ZTNiz-a?ISA5pGNeV4dnXijgFHWW3X3WUNTnR|9S4Pg;_twC~eg'
        'w$Rzps%<c>#>&*kRJKu(_e{v$RI6RFIueV7vI~_$F&z{Yn3m*Tp2TI>!&ISnN<xx)PI8&pt4+)%L3KhBQ;dSY751Fh5`?bKbYr3h'
        'NlFXnRS5nqV61L8dt-!&a$S7oiq36VF=HWxs8^Y1ev9ezwh8)2WsjPrRMPtJX&FKJ%~F<O5Cbp{!)t{zVqV(*JLeNhXI}a7)x@oU'
        'zo;BQi}V<PH$x6==Y|gYSgKblqG<)(y=L@e(lB~KNpba&3jh;s5%Mc}R-F4T#j0UJtX->mNs21GWutrxO3Ff7dbF7H14Tm|DMMP^'
        'l}{vtVkp7l?`kBZC(i{9>YdMX-DUL`;_UKy?cdD$?9%~L5N=vTEY{LRE(#{Bhyp`AR9}9E=$uZSA{ym)oPgpRRB<VW-DL|)UaGpd'
        '2h0Jxh8S_jqK`>1$kJXunk&>sKxD&Ac4$aUl3YI8+0&urqCE@)m^u)Os7=AQdA?F9{J`O9NUx%<NJ2=|0z#eUoHgUyRK2p0GhNfE'
        '`jNZ@sAI5wbh+;amqRVn;jmc|yGt(*IhBgp{Bq-*UTgMiXJV?P9-f4lU^QbTfe3!@Ej)sjSv-(Sl_iTAn<}#JR$fib56wUc2{Q={'
        'gmKH$##~*>9=|IVb@V>H^1n0j-aZ}uy3c6`84Vb-R|LyV(wSG}_^!_il56@>G<z;JRTmoAu#~eW8G3xTJXRFh#Yb@1LpBovUuRbH'
        'mvG2LK#Qe(GwX7?@Uk4<SZvwV(ED|C7p~LU%TZ>b5E#pB@>4AqwOS!@ZJ|ZX_&cpyu{7L8DC(JU!vsa9dm6jl%*@X|W)-ffOnBBg'
        'r9{Ttmm`KFOts5Iw<>+Z)%A1OKJ$2Iv+H8673$M0L|4n7df%JV)(;Odv|DXUaC{wkcU(4zCwpg*l8Kc(?&H!VQY!<rlb9kI=RZnC'
        'x5YgJmei$5L$tb>bo0PiU7I*(1FTA-Hq=_&%b86&HKQACYZbQO>gmckmTI<|1XQ-$Lmad&W*DM2`yQXzK9|<?`g+!VC(!t(TrsiK'
        '{B5dAGV8ZL9(FfKbvXW>U*A!8fAC7C<5Kx?BT;p4RPBi1S1Y(^-+s242?5+$eGicOZFX-Rsr=c5P)x^sf;a#PizIQw5iz?n$`E1Y'
        '6L0#L@&+6O);ZjWL03Dx?5G-}Q(omsk?viGj)zySpI5%h;rac24pnQ!%*Y$*qqo~wHiRS>V|&e(EwUrQAwX>+BIS>?u&h$4?7Y>W'
        '28>_a^*u+G^ZFxroHDf-9j&4w6h*@kg@6z<_^t<It0nrjPxvwV$4gqboI>oShhby=?NUo5_uY6ui!fK*;tQOQD*C&A#;?^;N;|{$'
        'hqUQ=gLQpgv^$8}^Lsb=2!_X-UGRiCW^c)v0t|^F5-5G?OG1gGGbbu1R$7_bUun@{qByyGRPo#%g+3z7JG}7V>8~S2IDGzZiPMjD'
        'xlV6(6^5?SbeA0zxu0VBkB-BI*?kPdC8sVXTug}BmnoTABCaPyfTps+8$qXu*5W&k@M*@bv%;H9w_eEKoa67mhnV@zH3Ct5)o945'
        '5@!0{lBJWfZ(}mOgdf|>zi`WDO3j4+@2KO9@x1hK-5<Xq?|Z)!lg8`0+&1IG>p8f3GkHNy#g-vYZd+x&hCiq=t;(hA04I--$cJ}^'
        'JVTJifzo6b7Ar5fw(d>6ANJ=a0IrX%6A$Y^L^-Z=iPU*;(N!xxI*;{4&Y^E|WpYW$SrAnI5JWQOL>d7#eJFOn=D>i!@*qJpaY>hd'
        'G^V;?`~PgEm}!z|3`3E>P%}|UC5+0e)y$JA+#9}Mn{HF%tDlC~>opZN;|rXnSFXf_1~>=J-<vJ#Gj+6v&SSy%+at3x#gSry4(}1!'
        '_xnbcolTT=0lcj-c_DaUA_PE&Le&OFupS}#+L-u8HFSOIy}{s_5i$|YTIV$v;I5*p+eu!ZaWvc&?k6JDnE)>|c-~+NE$H6t7kPKk'
        'nmo_nk`g%ZUyJ8hW9_v7^P6&wZ5H^3tM!~ykk2&n+kCEZ7t4;ChC-Xp25FQ@G}p@c*ck#U>l2rqE?jvAWGu9JG1sno?xNMMNQ5DI'
        'dyxy-76WoPWoV7oqY=pvE|5bqQV#pD+EeJq0jM-QHf65nMx$b`q#&u~j5@fotKp7eXxTA?zbGu1u$kcn&$89ns{-`vu7-lYl4syM'
        'Z(6*Da8z)kMq?M-bcnmgGCU|O6{e^~lr8N=gAk$0619xbe3GrS(y78+G~Y0;scTq{GhRCA7d@~sj`dY!p10473+FSOL|ZJOSD}I+'
        'S7b=4bIPj2BM51WTr736$r@KGF4=`Q8KGbp;W(<Q1=6=j%%=<&>KJZ~wAdw)SCK|BFe&k&^&NUMy|lSh<-t;gc^(WZVG8Q4Z^$tz'
        ')D`QHfORvHinjy9a{-+!zka30f@K8T%*bLuB!!8N0}hL@En>En&T=mu&rt2SeoXh04z(r@;I2wdYhPri^3`_Ukyie#ciDd)J^@ph'
        'Kd1<S6jO`5Nsh=@PC}HG7$ERPPoxB+g?k~-LxU+)J{%w0NaAD=6Z}x3X^O<T`uvS>?<YflI?iNvC9vt{NnsfTF`ZU+Oxuyd5@8ZR'
        'vH>6{jkJrsfF|A`W?Z22ypCV7$o;-t9I~6|l9vBJ7QlS$#$rZk(jb)qK8Th@5IGQTTz^&iT9+fYf`N;rvaPjI3~>;BbQ8qYHFY?='
        'TF}_s;|De(fou^4YDl1>=xxmo#Iy>44aaX)5evM(?C5TFy6irXGdk-vVxg3Rh;kv~W34NE{=VYxTL1*h1XCd-%p#z*`IT%7Oq8gH'
        'b#3-4fZ~|_4*StfJzM^cWQ@ty*a5iRR(ArtrWC3VS&D#9YZs=0;`ST89mjX8fQn>_iN~MOZn<J8hD@G<{%zY|Uy97gh;1M{$QDFo'
        '2VM%{(PvF>rMWPR$MSVC@AWv{r=;HE2bcs4WQ=6>Jk70|m>dbl1(Gv0()NzJbSyk;v-qqRjEVi#2yl56smq%i6o2%`6KP#1Q)%1g'
        'P@f*J*z-3QK+xaQVIoqh8HQnwwdWU&K9f~sz^U)RR-#Omdd^}}CPY+l40p;DHOkIvdH|lGt6Z?;?YCK)Mb`7*62-*GODbxZwi)-)'
        'iWX0gzW6rU2Fyok{?sA|ftyOHd{jWrimR7#D0<r{0MGZ;$HiA}wS!N_x&Is~>tbh4ugN_&0p$Et60ttU@+`$6IX(i&5lq3y#YYvO'
        'uN*=7Qu+!+?lLeKD;^aI0Jw8&vNLUMsi)BLBMC}eQ~9aQV2j?R{kAdNI)W$yUE$j~EoaTUrM$lr%h%U<ug6CPb?lv5I@?^{YWjYA'
        'OGam#?)bZj9ya_{co0rGGUrKF7H-ysF-Kjrt5#M+c5n1M(YHDzvQcB=yefN4-I0y{<ks6UX`6*>9|9$9Y6e46nQcu!2%#=FGqh44'
        'GhQ#dxMT&iwM*h)-CI*3F3-~h_PEfA@e%?0t4|JtY9r+^S6x=8qCE+wz<!EJZi{f$@zo-I2o3bEeK;5h41)((BOaBoI*~5ChSHd3'
        '<tjz3&nz}jvnd#vS-fR{qzx@O#kLX-k$V3-BYd_J$laF^Ql>MQ`KAV>X7Do8CU1_~u87S4;gdhK_WC<$MqjO0vym}vlg;;=BJFs|'
        'x?Hzjs9&x;t{S>+4X(}c7SC3>BKcPyT+T~M-hbfey@J#H_H9#%$ujD&yd?6H$&P!ui^)E2s~4uZ296XT*+!ktX$L*Bbw?@#0CUa7'
        '6ax)3vj#2<jgYTzk#Eb6P9pamhLu$Kyl&FT#JZd{58kYrWIHW&c6yhzy6(^1dfIq>Lw#S*%HIxd$#(i|g3b@jz%lkNd_CqA+-CkM'
        'osZRXHQ5cZ>uf+m|H&7Z>ka2k$7si-PS~gr!dh%fN%Nt2WvPM(<ic23MAPBXf|=317TFgXx=EoD&5I(CRe;o#6h#fDX+G*|X(p$P'
        '(~wezjmy-S&*vWu(t<D>$W#qkXe4Pk0rPE%o2i|FgOBy50`^$(<p08NR5}6VB^vARcV`m`271}lCs?JBg&SJtH2~ts9D)1O&Uvv{'
        'w|63tR#s{$D%NFZ_DkB4q{;;e0mvu6f`P6DinU1fMKx#J5}~1#arTVjaprKtOc&|l?3SaMg-N(aUp>7#QttO%0^!~GYJs!rsFD*^'
        '7gxICQ(meP6@;mSb63sy8p{=2{jI&-e>-w6S@RYLwd!_TR#c?vrCYalfGA->27p0>iM#_jr^@FOPg*=B(?B5~ddQ;M@om{h*;x;*'
        '(e*|cBzTEX;NoH0k3r{-w8n-!<O@M`@@3gBvM83fc@~Hlh=DKj?m-$ML^0_twN_T|`Y0;KmR>sX_?|^;c3e5QaBpw^C_hfu4=?R<'
        '3aMs>dHHgH3({|I&4zZ({?Z|}T>lB(R(TDSjAhLPAQDDXY48w!tL-PcH#X2&KUt77rG>Qnr_gI!`DY-cXML>1m7a&iQevM(m-u}#'
        'R4{(I^Iqpi&fj#n1O<pXqyTjoxG`=Mk7iUjo|-o;uxNCmdc!0Lq+J3OmF`A@p|vhvNopd=U#@jrEmMxG1ay1-!*-vQK;ZIe6?Kdt'
        'pkyfBjsc1W^105lMBCH0j&7}c?)6ZgmlzQcBFbb>GQ4B~1Qn$aJl+;1(W8c7NU|^q0!bHaRUAoI_1|s!+&k~r%a=}Fr!R>KC!<fj'
        'Q09pMcpq_nVznq9GoHVtK$~zvOC3Z&tD}>OYB*yOPyogcV90o#&Svr%_MIZ+*1n@XO?Qj5EcHEAYxi<Z{k$xKJ35tP?0O$^?Mr8P'
        'JU2;izTCG?pJ?(TD9nyAraSMA*Jst?PBLBz>f#Dh1o?Fu|I5qnrnien$>}bQW>VCurW=K5HPyI*cHX|;G`&N_;N&?$^YQn;@O=yB'
        'VB44<d)@LIG|4fC5~v@e?0TkYc2I|7p|3xW&*ybtMq(CjQje|A=6s!-(ddcgjPF@3&eO0gyk5#gH7KYtVrtb8f+^SOc$SCH&o6nq'
        '&7&dw)xY%D!gVIL&NI~ZTdvQe${HH?)Hiajd@0eRjeSUab^6IX#$@f}c;j@ITyGsu_s_#vsld>+j0oIq9HW!^eg5}L*75s)ALD$D'
        '3CiI;SC)z}L=3>$GD9;UVygm)jt1xglwb-H1T}06VPqR(SrkDnf&{*h5f<nwrfi^yK$~G$7|djW>#zbE%2cc*B#KE01rYs{v^1LH'
        'ni4}0#-WHv0I~#vDr1OiRzeUK8qs8e$OXE|0oG)a3nbGq6quC>CXmZW7>gzuWw#k5(pExZX~NkxXlOt((<^SAz?dk*>ggneHiD2c'
        'Zpm$#yC7+{l_$Jp&DgM~y||+Zh`ajL12s{F)h{+rj7>XWMUa3jfeAFp0=pOx(^E`^VC5=`lBHv86o!p7sie}f5Jru3IExEtptD-K'
        'V{gArCOda(jugSkS!*q~NmR>1X(|h<c{iZMDBV~sW;mNnb(T#qS%ZuUG7F|rRaF&q)+?78Suw5+ZmFRSAhpv9t|fBmxI+=j8l@Dr'
        'p4GW!i)*?D(qc?aCXk9&Vofm9CXmD?m{%FAO<PbXisc2+SptyLQddecvA058u&mNoPB6sFNSdZ)F*7va0>D{}T-LKxxH!Q>7`jE2'
        'xqxD(QsGMrN*YF0mWHpWhJ;*Yj1+AtY2M;RhZM7hOhCwk5T&G7ZV9JG4M|#sOmWAYvsZWvS-RDklEsS*Nl{h`1z}l<Q0G)M%_)tn'
        '3N-}FBGS2w3gZk+YE;|ehM01d;@J^};^G`-G13*0K&pXQ6$)cU+Nl+`R5X~*x}n9S>YOB8MJLueS;Gwo3Qcsgi%lhD;mu!e))>Ww'
        'w_;YNCe;B~Owz5SQVNOu8>VCpF=jb#4m4Xc0I$y_*0A9UI%BG;PPtLUC04L)w6o09F73gYa|)tDs~MJ5I6~_1h0C`XVOpkPV{+iN'
        '3dY$`+q|%KO2CU2F^eHpklIm@B9aWofJ%^tCX)tiNeVGUWHupEGcF;Ge=dbcalPZKAy}mo5Da9MsJW|C7{69(K!?0!Brd7KV+E20'
        'VJ=WFn#nU8Rpb(?B1p3`oms9a@@$tV0;us@WCTU2a?G|ur<Dr1O$@0BDNz`*d$tm;Q%qTzLggXNvk`hB4Y=J>8I-GR^s<oF_l#sT'
        '=2s{xAzVVBwUZpQw^%x`3L&jrb5scfSwLA#pjRbm3yhe_GL~o<<pWM-6b>R~HCkMPAR{bEq}pxG>A^)Yx~gLh!*&0?4FX7Tz!ieT'
        '4PsFeK?w~2p`+4v)B&3jQ9e`z021JXA~1lWp^~XeiUJWx09dFM0!hmt6A&VRED;C!A}FK6fQnmI(_o^0+!Z|>SKh<{JXoMT)I~$V'
        'fMEdjQB0&6B!m}x1-c-%K@MbA_>u?@<;Bf{l>lD)0*5v#iH7oksHx*c5H#W_etdky5k$;_j=TWc!50)12G{_V1s!-GR8raJpoj*1'
        '6!Vcm8;Am*P5yKxj7BU4<wBqi&%e;`3yY3a0LaO|;{1fqmb<l%!PEGjek34AD|Lv-QfyuBazy*~vo}U{({i0e?(C%{JH<^?=BkWE'
        'P%0j2u~i_a&ATknJ3S&*tXxp8&pp8~*7^F5Q5$%LTES1?t$eg&Bxf-TKhraMiqha#XMoflF(fdW1Q(eQNWle0L_`ok$OzeF5f568'
        'i8|>*bgN;k8HcopgNr?L&whq42P*jMV~JyfBjt$o$$zwcc)S0}W#x5?nvaGbO1JvU=8MA1L059-?X`i)U$VlKD@yjgpAO@xoo;a}'
        'U}g>#eoxI?j9C%grgoNzcftL4H}YLB4x!|6`1oQ$;`9<u|CKi)hmps>278xQREvCAiwA87r8}cJCOvBtS@s-il|c0&cDc!uouBQq'
        'vX3uFa}12rjLu?Ep#x1Iu~t6Yj?Qe~ncs`mEhjk?dGq8L4M6gKls%}YkosGUaz@)p@?z72V1@u8vOi?~r;cf@PsC6Ph(-?=KBavh'
        'LWc;lBnS~nBuOL($AM5JZlkoD@8#<I|JC^3x9t1>>WrwovWa)XRRw{;Fht!EMQ20`2eQun;tVa56ACUEXy8vX@$I}E3N;3G5aoO-'
        ')IYO#M=~{?H6yqa=BvTrJI|6%GF1ANiC&=a$=aJs>f!iZHu;=XNe{p69;MyxZ-wd3eka?rn}d`1@03PQoV_J^4W(h7#<%Uw=j%7$'
        '(QkV<YI{f5%X{1Y6C%8feb5)$-!ShOl3itN9pGT$qf+ZIB|JUa0QKWUg8fnZqbp(MecmtE(D*MGpS{iVFE5CKcm4IPx64Mm@Fm9n'
        'WI}Ll!v{#hB;qq~Ei;3Q67Rj__w8{>OI}m6nP8PI=efztY^3*w@;a5Q<s>w)T%n_0uNyu1YI#@bZY%7s;hQV)2|FcCD%iYqvCOo+'
        '_c*w-#Z@hk(3jx7#H?hFjOz9FO=r-X3H3$gvh{qcjHjI2&k99j+u`;QrNIuL8MW=1R%*<^RO{IYL$g}75@Uk8XE-qljKKk0IjKYM'
        '_-=Mo&+32K$Z~kAwDBE(sDCJvkpnYT$@K}vOlL;(wGm5w!T|lfoi9^LHC)SyjOR147UF*N*2m{pfrth(=Ncd=`uX)pW}%F&WE3fF'
        'x>G&f$$|<3!CeX#s!_8(Gx6UI{yv|(;HYx283F>qQ5Weg7_nG~!m?H$;-G<S`DztVVx(BHf{{Q_Q3fCa&i{3ofU-#xK2-`bEJhKL'
        'gD?S^8H2%6;Bgk7PI4i%2H&o(*SaDQG3|=eAXBWVNeF&^jgNf<^sqOvDn9Fd+jG1gX5+xq;Fkftg;jhgTPgvW01b!;NC4gd8RhLa'
        'E*qbO$5uhCjQv05dG}sFn3%thZFfb-nUjL=w^}f|-_`gnWPFu7Tsy9R->L4Tdd2T?lO@9^TRAhmG#RuoE1QTW0nz0g5-3nr-K72<'
        'uB`SCmzu;B+3VBUah23ZLEOW*_PRa~SA#%a$1|GvXZx8Cdk8uz=^sQwrQpNhPQMA;+I?jD4|D1LH);oD7CqLg3ZSCMC^4*}DyXrF'
        'sEDOWUy%W#oySbcBqWkaAtWI&yy|{D^&UFT7UNsn`+q&T?D$b-r}98EQ0j4gPT1{^H{~_Jw|=fWmxS*7^YwGt;>`5upe8&m%>n>b'
        'nYy{V^EXCK@y_UdoDNykI4V!eG6yy*yq}{;tsmPiu6q~OxAy)#Rbp6S=;N$guj#2=Abrg1*;S^n_hpML0@orTPHLcL_OU*?tqG8K'
        '$l3qRnN|?_`)bDe#z%lp24G+@4k;r*I?+dy+<({kTHP3|1orVANF%r;k%SO}DQOW`)$~5wu(skp7;@nLJg|W1kZK5;ArUUJt&4Ab'
        '0i7&99mVj&0q@+Y)O5MMBI}Q(`6H&Ue46sLU?%hu(rLJJq6Wi4Lku@!w|lPxvG;chX!m|^+<d!$1sqUCa>PX!P5Qp_mT)NFKtk=Q'
        ')IeG+kevp9>Q0yDx86qZ<#@R}-4Nl$p@N6BMJcNah@&J@vW%2|2hML$0lq!|s?!IPe$h6pCu-12q>=XcvEno~=ef?*)vhj?bYA+t'
        '1gq+~c=5FUmaYZYN<yn+oY8aFcGg^0TAlN|c$Nhz+TO#`+Fi%m<lCE>uhG$A4yT_;e7O3{sSX4VGzC+5ixH!77=+{l5P*O)#vvLB'
        '?$o%JXYTsoZ;wIeLW$8?C)xTWV{T+hVaCg!qqOYieA<*$n!D>WK262Z5Ci7mh`gDI2XhrJsx0*xzJrCK(oUCuiyThAd&mNYe3C#!'
        '9kkA7Hc;F^Qe*{2QDBr$PMVNmMfptw1I)(|qNSNClfwQgQQ6rv;bwx;>{!-HOW<GY=uiXD=HKk{8%P9+dDTMseNnAt3Mrw7Yl&NU'
        'lN4~98xm1O08rB7Y2!fBw#;tV1AuV76@!}&OsD~TJ{^HN_1>wV_RQJ8Zun0{mD&96oq4b{E?;lxUt>LwZ@T>+@%leayZc^C*=LVo'
        'JOdS8#L~dPm5HT>?8ezqeVp}XgQnQ9&uT3e6C#7`(CmSUt7iz(p2f#4)%>2d(v<GqzzjXT0~8r2dm*+C_{2;-VT_fI;-v3=<Ow{`'
        'bO_A$5J1`27<!rvo;6|mtp$gjgw_aJUg<N~Wx0bMZQFj1#%?(?2RN8wQ)*Wxz2AHt%F;7vI;h&)E)uCt-uSM(c?hIv@wm%U^C(BT'
        '%h)>%t}tW(IYh{yK!8I623E^UA#cF)*IK&KDiaAq;dtIs#VyGw4g6K<=J!@9Afvao9w{@M(TC44(1-{eG8<+ns+=-(Pi)9*ttf$k'
        'u`0<4A(3MFX<0U%6Vy)@U@HLI#T^Onbpzb6HqOI-p8Q$e@fWUxynE9V$D7+-oCsW_HpWsk5O9fXvT+_wd&sxV8ly{6oL!|L(F-7;'
        '$b#j7D7HahK!gP^%fQK}8MMRSHXPgH?ViA$X3BX|a`j}=AV23oD4tF!nRs$fab<=w1=3FDVh|QcvsQ{$qrwRHJheTZuHdo>su#7M'
        'UiuWbY?}~b4_RO=3{8nOIqRJhPc)*`I&*z@Zx3?=mTB#2`h=*k_||a4D-IJVtzqgVN4lRHoHI;5&Xi|1!H;GJGP8J6XdmCFRGUpj'
        'cKGIuDl=EnK=Sw5=HrJZCY(?a8>$~Rfmm!xle3&sb)>1M&46ntYmAts-KqBUF%2j;wI@0$<muBVa$S(<hDDwXs{SP*Vge@&<t79L'
        'UlgavGoojKY!F$3*j~;F_!q2X<a+b$WT@i^Z!+CtPMU;Cmn>vc1dAZ_crz;6)gXsPidBkwlaEh)ZNsI@dj|>0a=Yo@htv5pU5)o='
        'kAMb}DjX+Pak867>^4ezC`!t}3(vjIx`D4Qu(kn5MIwcrX!WK|P^hr)vw3FerfCne6GJUZL+ACaD?+x6bxNMu0dmba;x*Mt$gkm='
        '%oupSdE~OhQ_&eV_q?TGc~V{3rWlozn;}CGuZm+2BQ*3*84MvZo5FaeBoSoNN(u_?P_w9oSrAxC$}H}++EC>y1Ua+~yg0x(K#L$6'
        '3@=J@;6sG7Oud*;QH1GaqIAkkenFR^YdR;#abcr&UTpD&XK9_cQJeaG9LdI#$+?aQqce*$R`g-0#cZIn8K89H__>Y&t!OxYPs_<B'
        'A>?-CO+F_>ruk<)X^!rR+1n3>&1B<u7#-<fmqW9jOF3{(1gEC1oDE;dUfnmgdazqzS-X6eoLRKan0O&GeoV>Y-qfh185l7M>036!'
        'i#&~yLoJWWP|hsxd%9lEKJD;KXJ(<~?Mc-XyXl>yf^CqjIAQj-VvmD5u*Q0QXmr-{8aq-NVsz2dL*!{uYf~6z6rB)K93hCcojm^g'
        '3G~Qo-cUIeo*gXP1rDs++JZKwgT<uZj~FT>IbqQ_OhZVe;)PEmIw7~K50_7%`~P=fZ=hiw)Gwd0g?GMJy)WYNCz!J!Y3xy>0oaCo'
        'vJZg%Bz!vC+qQwgoyFK-SFo_ldK-x3fsmq#Juh+aDC3`GwMw|3wSWS%6*;YWz%2vnPSopb*c_4-Mg*oR3ibWDu8~EPpL35uR+yS<'
        '*$nB7`g}KLh;g$gWCYOIshJ|QRgWGEIrzNScc1U3ULDIe{*HZbYn4}+Mjm$9Zp8~m6-i?rlcc4l9<Bo>Ql^e7ql`lvPM+;Kk?HYt'
        '^Qk!qf(tA8x-oObC5KL=?(TXs>i#F{;<tA7dc#Pvyg261XW^yVtae`sRIYgHf3IGhQT%^{!m4`r5%?-tIAOw!O~cjCI28#3c{HAH'
        'tr8N_$9W2XrBa}wAQL|<uj4zXPI}D8_CQ)O2sN<#c)AEi1RfuwjhO4AK`|15H76iO#zwckW;al{m`GRH>Ovdsgy%)h`&F7gs10br'
        '>|zX{#Rf4DVFd0lsL$x2nNo7zHSn)YoY8(i?fW@%73Coy(hCd+BMfm`y5@4Q@{(*-q6TIMRCTQ*&zhh_9*iq6X4xX)7=*y+d*5}Q'
        'tAFw9U>NG=1gP5nO3H>JfRB0@&!{-aDdDot6853<c>|PF-HD_u5;5!dEqlgJ4*DMs&fPj0!V`^E-p|UoX@`+gSDR1P_B>nzXly-%'
        '=;U_v!;~|c2{^fkw|@c34KA4E79txBh9)v$kozuP)GK7fHPD5|9(Q`kZcjRk((L#goKHc5*Ky7IJJe@#N}NViIzA~i*rhyuBa^Q9'
        'N!^wgQirE#zW>IZ74A)^O<c<<<+H@@-uMlj&kUXE{#56h%|x<Z5hRya#<v8KS#dSfsMkYON|B~}$%!N>-5$N%tD=~4h?PS$x=iKj'
        'AV^I|92IYc8W>|HFNWy|lVXB_a@$Tkv?j!;-vufLIFfUy8*oNQ9H3LBhemQdJRBE%Q<qE3EQ`i#=5!j>_3g_g$`Y_rNz{RCh-a6l'
        '9V@=tpieUh8b^@z`i7$-A~Uttx?!AN8kGc57@~>LdV##naOY2=z&4N;NcN?jQXC05Nh(T^*EVAds2zP**)#6B;CAPFIb(y)^@1$j'
        'gR$cDCkZCF5#Jt;s|QtSOKVU@qRSFgsJ51gZM3CC6hu+Bm7^B5MnI*yxFQ)8ttwkVQ%@=QUMx6Zj1De!9OIqvtS6{}-MVOaJDbYf'
        'z~0WBZ+tm=@id*a#v018PFv1lh}PFS9eA8(?(NgAl;?Hlo;8}$oSVA4CP;@Xu%yd0cFR7U7b!;|kw?LkIE1TmYO7w-E~Si~6tErO'
        'a;qGjClK)isb8Wky7I2&g{aqN<!5VKO=R8~<ktD=hc9-i-PEe}r%l}g<)p)XwVZKj#*}(%jT+;9Gg_dhJlSt9_cI(YOU9QoM)=lk'
        ')@kC_%{NYEYP)Xq`DcaBtiF199(iWI5;Pw2pCtL&o)k75o@@z>nzkEZozz&Tq4&EuXPGM(Xi*KJQ>;L+>dGwma(t(&o$kBrJrwqR'
        'yEqc^lB}mAgpl2uIW=`RSc`KC&6y^KjIvmr{Bv8Yjz0>x&`t3Z+d3&dg-QttQCxyiCxc5<6oR?P$yJ=XL(yWw?(Y{zr-8pq&&i;0'
        'dGWpbvtmuK%XOLCUJ2miH>)%8t=~5jcF9>3kz~yHE^fQo3~yaz=bJX3T5QR&z{)vceSS7M>-Tloo<!TvJzWE~`-2WN_tT)ntMdbh'
        '7X>6Ho|GwfkhLHmg>@~Ez(_ts?hFci*1Pbpdy-J~E*x~NZ$rS=LmR3SqCs$bxspg-@cGOq#dl7eGe~C%>h$m9Qb8wXf(i#GKIV|f'
        '95GH+jDfy0Xmvtq-=)SLh=oJYN<8$q`CT)fwByyMBhY#^t`6xWF!iWZgwy5qr?_CTil@zVKR@5_M$W!@<wv>`4>+7;E0>ck%0jpz'
        '&(Zh>%+mwPsv_{6?ChRqO+KeixgpV$Vl3p{&Yp{A9i$1<qtBpgPQdVM1Dib`EjsV2c04ZPb{MA&^%GG6O|b3f@?ko@Je*`a9C}&{'
        '38t$!VUK)d@K#nz=5tM795yH%Bg;-xSxgBt4Gx!vV1mQJ4+d?W$uBfAls<*JDD<Jweg!YF>0D11jI8eOMyVEP5sB9`dMZu6OrA{X'
        '-+WT6@^^ThHgdy;8w@PdI|z5C++rnk@$|RiK=8Y5q5cmw4%@vC8b_cV1VE5%J}2LO2iN$X%J)2mT^e(vG^&UNxkEMtfJkKce<LY='
        '24svX2eIeTXg1PrBhK<=8BkzeL_-OT(^AC3b{c7*MVbRLOi~hn=5-v#EE9O!6D)m%?PtFC6{miAWA0#^dBKHgd@09~f^TDLT>^QT'
        'QsM+10nz8NJ;zz~r%L}lmh;+NIU&;$q4S-hXihqldj4-`4XCE6lvRy`ej?=9ep^WeX{W1vnY&c9=p!21#V9e*Ix<xFG?K)cb{q&S'
        '4EC2KGTQm6Ga7Xth4Jw?MGD<X{=}8$&gwmLM^y1TUWs@A0Tm3?cYC5q)E60r409OW)75mM*mVAMR#=i4Qza6ewn<hiA{ueJC$+RH'
        'YCu1~qOZ+|JnVgK-bMJTd(XT3I;*@-34#4`A3Moj03BqZi7|*zo$MCZpoWj5FPr#IK1%P8;&*$V^iX_JrOQ#NQ5H`HOv+kPr9pkN'
        'R56u2$#SNd@6vsj^faE!)|Vt69Wp8O$YX(L2&VJkiVxwmF(m@w2m}KT%8X}-lpK95w_U$gd&JRG>}|KtSoL8knZU^YHk{s)qydZY'
        'XLLk?gfH-iX&pgDm<tiPq#yvsAQr=uPSRRxN{)h0Pr?umoAwUKFoH}SxlCvwyk(|?xj1BN5YP{;T>V?<FQc!vQT|DMzJ=-S5iq6J'
        'I|IYyASlO#2Xh22-82OkQY=h`5sp%HkP=t^y2aH=bcF*sxt4B?ZuFHpkcNUVEQCZHacIZ8C<D5vlq4%H#6h$P{udW-(3foQ{5YHF'
        'gY;0%RFp<~S>+}CIu;=}u)MeY@?Y0Ov)Zfe$GOS%h#m7VH1=(G`>HOTe+OfC<m*9L%(`gX<0j||q&2g1YO==ySD$-5NS9T+ShhSP'
        '!$&h7_|FvAwwK**`&f>}MD8<zUpBKWHNYA+i@}!-%8tJBGJD@U%%>PfjUhlq10f0_Kpxd8m9)P*WVtA?*oDTd777ZZt5Fb8b!=nh'
        'r34h&@;+~w|3|g@Kg@jp{QM67O}s2WWih67y1u7Er@mrNOVvMniyveC+EPZU4?h~t?^&y7%H0|JYfbo8*UL%g8q(Gq+V=Y>R|r5K'
        '_iw2xgWIi;J<r$W_bPLu8;`3t(zfi>svHgWKso-B=1pw*Y*j-~_47x1{={ueULkIZ0F?fJ-9H(ace?Yw@9yVwZ-0hfVvz*6vb-{Y'
        '09`)xo?E9UtoT`*+vWfSeXKYjPtzZtbrYs<VQ^vD=T5#T(n7wnd!HRcI<`O2*;d!AU*IL@WI~ec5JE=IyOkn<I!QYhmPON3^$`G@'
        '7^)0FM;}^H6ao~Hs>|CA@6h*g{jl>1q(ih!E20g<!;no>35DpZVM|7v?ue?+X(L}T-}6N=uKK9^pPb@tzdPdAhNrsMJ&+TZTQJ^A'
        'WEjSOg?2tA4F$Lan-I+nDI}Y9l^l<$vm(m$KC^9oi+A)+kPf|cOP81r<wEd5Kw^lB#9}BYDy&tC2*HNwKt?Kp!9ps7#j$=b<~YZl'
        'z`+Wl+t`7Xg(;4@`!A2@SvXLHKo_HVxa57b9+PdUc@}@B51!kQqZ47Ncg{1QLk-qyp~10o<yp_(=RMpfkB>58s6w_J9OqvKV;}VR'
        '92&e<`+G+Q6yLVR!!@CX0t45#{NeMN_<L=wGzp)6`!DCe(~a28%C=J6Jnzkd*>8NYc{^RZMU;xa1I0t=l^!uWltD(65|g$3{=elH'
        'h5PU6B$;$4Fw{ORt2peu@ax5E_I2n~-2H3_fIQMfKE_SgGzRW6ueWwpNMHy6-I9<*2yHP-G{ms>2nKmJr4Tp603qBiexBxx8@>Fk'
        '$?@?St-WrMFxwk87JctroUz<q3gB~DFw(TWeSv$v`*yeZ@zKC%nqGwJ?x$Btl2rRxgq;?+kLA#EC!6^d_n9f?`)co^7Ra;N%zVm9'
        'j&uym{2q0^IDujUEiCeY3mFBNAc$rC6(#AghjZi{J5pQdY?r4etJ-oXtoWSl?zSejW6I&?il#i~ouAA0m>gSj_*>gPg@@39d}0#V'
        '77sT6KyziQ_lIn*^1A=iCx26G<G|WML`Yb7m_;7c6AL{>zPy)t+`Y(e_SnCX7g4j@deG4)K6iE#Y@uWiKGmfn^eS#lFF4L6p!0E5'
        'C-Jm3CfG7XOr;<&>8U_LP8@OvjBP_;fdC{%1Kxc0iIQ{ujy%*sicG-D51`b8Q$l`>wH@_plG$ni0Nkz80&}3_P~UGAP|;9`gc!t~'
        'owR!hHwf^vD4^;WUpJ#|Hkx@!A%?AHCIHqA*^;Dgi{WU{IiC`Nx(4gVpcn06w&nM~weS89tJdr5KA6ADAlcc>^j8!18_TuTi`*<B'
        '+;p5k>Czq0?&4uaH_>T~il^(@ff!>KUf4m7lM1Xvbl8a6TXFQpR%Hs9l*VZQ0t^5{0uW}9Be0U|Hdxy0>K&j(E<v@a=y;#I4Hew)'
        'UFraZq9_rkFJb<7seJIJeZ8wxA7;Cx0CyWd&H+pJeg7o$pit?Qfan;XO{{*E14>3zI_~0Q>#CM+)BlUPBAh5l0-zJBfI?bmIWa+5'
        'CR16k!!7mz0(}4f|NsC0?(=*7|Nr^_*Z+C@|NZ~}|NsB}_fO}??VI~A;0FB=01>;mN&o;5G*Fsore!@e(@CREJx8ggnq<j=sgP(g'
        '8VwBt5s(3(4K&f}28@TK#BC9iLlLG-fDJSoNv4K|nE=Sir>Ip=Q1t-N&<{{(XaE7A27m)V0002c0BB?y4FCWD000^^00003KxiNu'
        '27mw>000Jn4FT$C4FCWEhyV>V00R&J7(fAlng9R*$)ErLkdTNVBAGoJWYRRzplAR90QC(tdWMFEfY8yVKnz1bG|*^h4Ke^?0000q'
        '0LaOZ2mlQL05oI(14e*k8fX9j02o1_003kf000_fz>NR^0009(7(jpk&;SEQKmaso20^BP0004m8UO$WL7)Hurc4OX00000Gy#Mk'
        '_}~cXdaf47E7Wdu=Kq1OQ`t6H+iY#UsR6No+cFR{Qt0rECyK|y#6Yc*HOGg65J->)LnRd2Vd;Qm2-z9{0KLT&_;Egpbd<dcN_vcs'
        'I-y|z3S_|$5*GBxf!luTIB7*jtX0E~<9%a6687U4*XXACWn#S|3s9-e$udd`x2e@!imM}deK5kOPSOLtR?9nv?8R@m{;#a<y-w=h'
        'a?s<Mr=aAzs<YtaP2I(EoM7z8lj29hy;ZlARyeBho=w9!oTg2tfP-OB0eD^~5`+cI!J25jtg_gu((jI1uc}`wQ%%1gBg#nQY2sB8'
        'H&O!`46ttvceB+|Yt^EgGt-K+ywfGMv1xNG4yvxHr)Zl9G&Y-1X|Rd82pLKlNQ_G@+_how<{6o-)eQ173riCuY;q(`rvRxOApyW?'
        'N2&P+DyDMP71+kxZfmKxYSi-D!`a5?FIKjk=169`g&G>FZIE#{SlX@Hy*xD9Hd)<$^bS>{48v_MjmmKni4fAx62v!XURgf+z&?Xr'
        '{?JJr&X^>Hqh&;rzWyO|ECMtF#}Wb#VS(4M116F^<49cBMT4KPs<_u|uJSp$E?P!1Ot~0YveGt4Q>My=4ImA-1#5B_tGr>&D@|J2'
        'nA0lOguJJSe7>VB>}J8XF!H)IEf+G$!trE6raH-X6=G02$-!7p53_2_cr*+uBPl})0vrUBNP_cLV2XIejCLN#yb)5dS|?X>@iB0V'
        '@?f>As2I=k(V^!*t<}q*^V6xS?&t$(H>A8Pmf$ZBFaHL!8)$5;4JBib49`Nj&RR*mtaW|WMHE|}&~-TxX=SP5acyyM+&2DV8R2&k'
        'vU0*XO$1}tC7qldt1kmd6&01$^`QU(0tf*l3|JZl_XP(QwC5v$&VvpxL9HMHutvbtwO6e$PUEv67>NiQmMD&g9dobq!-oI}I2UQg'
        '_rr_LZI8+dF6ydb0u5pzeP+99+Lc<98ZZPnSIT|(b9}t?{OpgI8hgCwInif+dpVk8K{`!3Jl)Lgo><RLLzbnQVI^b@I|i`6m&SYh'
        'Y<;vg4&?=6do33>lcN`RkpCo!nFuyWc;?b6No>WX+^#b7Zy~#@(d_4T)t4}BD{C6=x2mSrtA-3!7KyZ6wTdXm-uc(EQrTYemD8(w'
        'J9`fO1gmS@MKfyzTE_b|ND)FgLc3Ie0HIH6_Jd;uPNtYd-$zvq&DMJVtsxt8C;MTOF{3b7{ptg6C!4-a+Jrz4^Ymy$v-62b`ab;!'
        'p5p#ypLOc{9v9{BAM=yVE^YLUMm{PXYfXVeU27v7O~w(F$lGHFKHQ;<7~c95vBzcqdhd1XCyC*3YwS~E@>!+f1||su1b>U~x6*Y`'
        'Ejh~8H}^YSyq3lq${X7Y#Tdj~1G#cs*V(^h|G#1Oy1qE$_^t0l;ybbXExc{E*x1<H<sywo7)0Ri_;t!<{Vx}9Ci-XEc0NW0uTqwq'
        'R6&QqcWtFk4YbXL786=^aOkd<Pn9(_-yN#;MJO@0*xOl3XfDv%okHVHrkr5MtKrs-sfO6Q43>0G&w-An$}rq%A+ug_KGhntu~ku7'
        'og1uPQKlq{pc^9#c-iN0bo7oFBQ3}+<fFPck+ahq;g%XmYRzzXTx}~cS)6`h!6?T+F2r`Wa9EBm(`l@<YQ2D!BW^lj#k7hT@ewT&'
        '_ao>O-x=9sL=BdzMO)s4RHF;$(<5U+CNZssPeWUyM$;2|+1XT0px`{;Y$`4D-qdOiG~6v5ni5;O@fk_0F|q$P5H2%W$%Hc6H)wkk'
        'N@m|*wO6V!HGiBOJ<<mJXYkv3Xf4Rijs052Hz~?{c01cfdy`8D(M+ZrV<5#nEgKdgWDrsDjM!mJxYKn4Gtc4|s4_`uLu`W?EEQYX'
        '7}Fz_DwJlc6>DmQ#i6#u+-b40&s|V#Sf`tbwq#WWF~uf~XF+k5oh$|}U5RAl+tG^86K_<z(FhLKgpys$RjNG}6;yi6slxPANZHS>'
        'ws4v&4$^a^!B%&+bVFgwXGPkkj(O*eL&@bYdo9fl6j|t^o6<QtD%;0`+{*l6jg2=h$C!ah00a?&APm8nA^-)LR*~Wz2OsT!iSz|{'
        'HhIk?$Hz0%y6hvfqiZ}sEoRN*_{!mepsT7dK9%1G)CEwFB_>+}=?Wji`QIeDG6J4yOb65;AQ~e0vkM8yyL+8}rS3ZuM($I7v;HpR'
        'ig2MJVTN1m'
    ),
    (
        'ShooterGame/Content/Mods/3461528683/_Widgets/Widget_DinoScanner.uasset',
        '624861b40925087e31a29ac0994e8321c7d8b1d57dfe931df55099b329db6068',
        'c78088bbf25414f4aeeab39f4210d5a274bd8491ba0e43af042292d45d0045b3',
        'LQ_OZMn*I+rvd-~000000V)6h00000j!*;u00000LRx4!F+o`-Q(530>u&%9rT_o`|NrOz^>5PT|I=INk=!uuh(_H{FH{o*Xh0xx'
        'gg^v90rzcI075k;)P{r927t+?fHVWr2c&7E4Mv!N21Y;t0Aw^Y85oLW(M_cNN&1;1)M(JtMxLRN8XlphjEshijEw-uWB?if3_!`C'
        'g8&4;0SrtN002e+OqeE200_v$#9$$S00t5gnN1o!L)0`4000000002c001;J&}h>^>UmE{AQ*)8(kf@+ps{i7-YIht^EJpYg04$w'
        'i6&ycWm-i~WrESl$b$e$ASQ_#7<@vS7!8eTVSX3;?Z3)c&C|hsg_*H|v9JfWrByswI6baT%|i*dHBJClDjWy{QW?Y<r1`2#HiFk7'
        'JCqIbFxWjg26yhzd99meVKs<kDlpi>HGC`$b3<b5P7-U(QsYLkvqrUG-1-eyJJzEVtQs62m=I^}7eglLrn4jxTJY`RHYkL0-XJ3w'
        'fbq$7<S-DeZsY-E)FgEAEQ!dNV|GLm4g#ip-f9@dR$68tjUaP5c_ou(KZOn@<Cm*((aox$wqtv`A^;*HF;_99D=*8U1VV*3-Cs}s'
        'brcZ+h&SG%L9&1cFNe*jkU-vA=|Kb&ZyK=xSsngXbBiob-^Mr=ZEXA5I`t;;u)On_#mo>1HGJ@CbxCQFYWW#fW>T$N>27pXrYu4d'
        'W=JIC^KMd*n~kFeB`qX?82_dKqPWRm(K0>lg?P(E>?Y#Ul($o*$B$N~81!!L-~TUjwO%XS8=hP_Qj5a1>IGygq7(qa>?VS#3CHzY'
        'moDWXEQdu6q(VU?f(Ta^=?y{*kdOrwrojwD4G@A2vLbgy1YWTu8V+tK<|Q~vG7xZ80s<zaAUP)=@pmLsg$WJ;-nQ^UT4*^jL0KkK'
        'S@;puQ~(?i|NsC0|NsC0|NsC0|NsC0|NsC0|NsC0|NsC0|NsC0|Nr1IeVu8u-tS`gC$KUQ@#A;9@1K0xhuK(M0p)Xn>GTpH2#MFw'
        '=)<ZC0002`54!@&-!!%ZZ+qO2eVgDu5}v!T2guR08Un0(E4yme)ie#PG|7&snr%zm^-bq_^Ud?Syl@9*8pgsQ0ss>xjDtpvH9ZYR'
        '37Q1K8U`TL^vR)-l*T4Tfs;m>XipPK<YZ{kra&|eOw{z6Gebh2j3$`Tp)*YY8UPWK42lUN2mt~Hf(1|XnN#&WDBDwNPgBX_PfZ$X'
        'Y2t~r${W=@DDsV@exzvi8f4J)f$1Kj)EiLI>NIHHq8^z|HlPnlqk5jCY3eisYG`aweyG#b9#bK-jg%5;5>k}*gw!6UjEtHz(DZ?z'
        '10VxHG6O&WXaE7A00E!?0004y000008UO&$0006_L_rZXPilHhl>JjrDfv;8K=dH=)W`v*)C1K0NCtyXQ$PR!GzNef1JnQ+0j7We'
        '13&-(0002c0imEoq=}_Bsg(6S6KZJ4WEyB`plHy|KmcfHGz>rh4FCYp01W^D00001kPQK#00000002};1c)J$hotpAA)qu34F-S!'
        '0iXte01W^d0000000000000000000003SX`o_>!(5P$C+af|=rTnaNrCOAD#-{kxa)BQBz>){z()}La_yk!g;pBlJHH_Dfpjz2BG'
        'L8&*dQ(qfv)rVy@tb&-q*(Y~Sle36@Q{-z#cwcD}pEJ#YIJott24ssc1c8tTz^)WKj2gP=R!D7OtAQBIlt|)qJ7tYE#zbdCL0GC%'
        'P&NUXSksd@mI6n3ZN>%&3g@MHX3lx&?m|!M`z=F*JxBm7nJ_{g3u^}uUA*(2L>7<v&1pAC-zMk5^grFqTHelp@>x(YU#Yo*5t&Iv'
        '&{3WwBJ9BKGY%?LtrYM1(7xasi@;*R6+GJ2Sm{AZno}q#0bo7W3X*ty9gCF>J8StKuSRD=5X@$*CRG4#fH~X_Y6R&*X%(d{DS0Hc'
        'LW5kDNe7>|{(TOUy2Dw+f7f^~y7nSz5k((r)izp))@h?65QqQ}JFStDM&6SCxE&S%%^D{YMDm~PaDcE7#eu-IowGalL1bjgR+fQn'
        '322l%d>U3paSgc*r0lx>zt34jXcF7OxKLB@UGe>+2Uc-|(S4Vol(5@Vf(?=*$E9UJEPIB6TruEmTt>(l1It^Tm^?=l++r2zp~i#|'
        '-jq<VPRvRZ0|Y?57?OMU<^^$+!&R`gK$yb;_57d=5Wxt*KNN-)e^zarjJ<U#^YcPs4YX4q4B&VmMhlvV0NP9Rx8C!VRYMA~$ZhOW'
        'P$wXa7$&?9lZTdXIkyi`f5l))4s|BfP!eEF5D;nr;)*blvPm9ao?G8%|8z(l9Hf!49R@LgR7z;lNYb1nMiNa5f?{adHbqL3RFxGK'
        '0+k}ABTbBB6S9yrI1+H+H!#9Rz}9)rl1R{QB<+!+DD9gsO7OC(qeTSxtr<O$ktws}%UrR^*^be$gtI=LD=(Ylco4#M<El>6jZIPn'
        'vP8cWL?R3cS6(XOBrUCa0+p_4DAtN9+jc#DvVz<M0c;SJB&Cw1EaxO*QYwm}afPgAT9HXug@sDtGE`3Eok_CM5{WF5II;{?*&x-C'
        'EsH8b+d_r5$x%?TQDu@XkS!&)ku0JXSc?)Zk|v0d;gJob8d<XhcKl}Abn@l#nh_Eh0stf(2Lk+4$#eCTM>|l|(MFY$F__?^j_oZ<'
        'S{gJ`$x(hgb)CdXg<};k0eF%kAPdDLR)mcSH3L%;8YJN)D(o>;4A7FcOhZUiDjOPFwKh_%NlaPRipY#YU7HbwO{OhDidBJDF)5)Y'
        'L{b4Tgg{}200>(~BJaBN{OT;q{!?h%hB)%FL>Z(J1Y;6_vI&-iwiRxm%jPp_PYW!7)f5mnTC^D0MGH>mXI;xHYc~((b3U`apH#Nk'
        'y1O=~qHj$HWXy}QARN%otC5xSyaP@e&boa&kAY=Z)F4d49UC`?a5BBHqiti=SS(wY8HXhd6W*O%rEH^AXD&G0YGuTt#al|5!vTVT'
        'i#0WMDk3zB5|j)mg%E=%peO(eAz(x&2v!NiZ+e!Dkq?g2(we?1-;+R|cBap~KP{4f$-l92Tn)qlao_h(xR+X}tMAPa3ko*j34U2C'
        '9#mY)o><kT6YKZ^ZVm_XWzlUM$_r(j@|vzE3KyFteujh#1AB!LK<APYz-|$QlRI!%5o_8l9-HJ=owm+1$IJc<_U7VrT^&2AIuI(`'
        'NMd_B8;m57ff$AoNnVki9<kRvT@9oPiwK=cbfO;*<G&j3=lS@o9q%7z$$2XQK)Haq>;zh%e#R?D>G`b7`rYhkSRCtH2G-`jhHo7N'
        '{;DcB1m40N)*v>HQe-UHQGgUM5`|&`00@H+2pp=U-nE1rO1myvi%C7pKiYDCew`%gNmbqFeiTYiJ&2a&!xIkcHfZT`VjZ)Al@nZ1'
        '6$;~#S0igh%)!p)1f9Z34VW|jX8UEB-TF<MWLZlKv&H3g{>yFu9Ne|<?Bzhe9_9)Gw>F|YA+YddO~!1VF3WCjB=Go3Z^AoPQztr>'
        'NN|IKH6(_};=*m4r!)&5lA9zlNjgcw#fX4(km5*C$}XnJiwa3QN=$+a^tuf=QP*&Gl;h8DsBf7(Jgjw@DD!KKs43sK7Ra0SUV4#w'
        'n~xhN3pL_&9ZTQ4*wL)FOm#*Y@@~_1xW**bB$31oVk9h@cXknqlvI(hM5>64A&??Y6Sg$QM%RKyq>^MtH-k}1CZsvKSd6WSE3tcg'
        'a$J}jl1hOpfU4whHojKFg~(d~Wa79vd$WQzZ-+4Uu6xXto-dueak%d9N4nkoY=;on5S;<O^#;{@t(W)OHux80*SN{sYT}h;IO&w2'
        '(PN-u|5wM!RRt`kN^Kh-9ibuuh1j9gF=57mB!sjd%dbnF#+0rpUaKOZSx|tWhjS5Hk`JpI*o!;yv0W>Rn1UP$)MDOY_|!#EB{6}-'
        'ki}FdRY;ZI$U|!)!Kg=F8<5a;0inY{@8pwY#2pf~p@f?d*&?WJ(3WLLocA-r(oNL`5^v6(=Q*nAgpR_Tp(Vk;f6%Ps(?EoM-5F>e'
        'SQ$`Aph+}ACbJYSc||iYEKy8JSVb8Y2@qt0kz$CEi6F6&1ql&?g2)UMK|xVLMk)vbtc+kRM1rglkr7~uf{2167AV1Bu|<jtAR>ar'
        'ii}|vC`JgQ6(S-c$pwT`F=E6b#xRUvprFcjX09E@D)#Ap1-!IxFKwZFu4KemQmmDXf=h8TFD^ZsPHs~TIlK{MO&!3Z8AU2ZtzpgS'
        'du!fg#@k%61$V8PXgC_xt)%5ZC`0AY<=EK_(z=mGa<UYSv?wUsB?JUTg1xE<qAbyxcl$;#47^wrZLu#=1w<5*irbnS1$eH0*yx<t'
        '>e3_kXu_oLX_Xd}yzKG6mPvTG$z-P6<hwZ3a;W7}M4WF)9p!_!un1JMFmKore0&~Wo*`zPs@C|qW$<H`-j|8S@~7*zFVM|f042){'
        'FKxfI2_rip0qHiSkj=Kmub%8Toa)vT{7YzHNJ=b_BBJFyGw1tSwl*ITU;;=1Kl*8Bm9m;i49A4m-svcqk8x=Vg+VlsjCYbzxfSlU'
        '+l`~j$7<v-APpN_Kn%$du09;36|j&Y1F|*lJKTM=fGYAza|UMk*3bzH{}~}8mEvk@YId-i1TAgql>*3`<%@c+@CBq*54tEQBZ<vE'
        '>wzLIT}4T?b*kEUJ}rojpLiUWE>W?{zKVs_a(fB%3?K?|ji%;S)!O~UrPR_S2o^0DGc*}iFQE1u&ljVaMZdDvTzJIVHT~8b`i=uo'
        'k)gm_0E*GnqX14C;s^!xf3I2#fdw_4A@K+SAW=B}wg=L%ge%!JvkQlz&GfSQ9QvuF@+XsR;ZQF*yyCXJP>_Szuo{u|ofUkKWu@%<'
        '8hU#)nN^e9*Usv@$}+J}2hjW&f=5HJ{O`Qq!FcR!ar;e;yon5hQ%K=_nk7X3R^lloFGuO2)-nZUyDacn?W<1dS<Y}t0IFmS?YIz1'
        '$c!~zBvEHVI4P~%V?S*%T}Qpw=gAtrk2<$;>Sqr>*1!&1a2Wyur72&YPtc_Wcc?q6e<$nPb3jBq{!oBQ#vlN3SDAh3uyYQ9>cj`i'
        'Rx&^targZVEcU&?O>bJZvd;(yGaFu+(dOIe6)ty%1fk`;?9Yn=)S~jj?^3KmFC$+59Ch}XaXXzY)u+4Pc$Qy(KYNCG)@wz<X5~Lo'
        'ox}%4Ylj*8er|+O>207q@8Vl$H{MQzU;5_|Uqj}&jE3FA`*f&+)biV3+}-!u6f12!EH!i{1N=Vs;^dL6^g<d|X1YfUb+{mWb`@GS'
        '^DJ^ka3BM>#h*%$(ye(2%Rv&%@-OgeP@}<T3NEb+iU59ZZIG>N-t4$1^M|ZFYL;-w2Ar);CQzkTrJ&Va=HBp$2*uq`#U=&huyEC*'
        'N}=dr0Y2lM)>xpja#!emhn9iRGw9YPfBvzASL$%SJ)>9;qj78gieSP$iC`kYX$A-&keAg)?o12`{uCeR)ktEalV8Z=F56=m$pV?l'
        '=<Qa)y-3osP=_AYsru0;u?Q+q7{4hkj7;|2jzP-&o}&Ex^m;E_S;clp(Zh|N?YOrwKyW52R-_w@Bi+OE<BVwy1~;S#0;*p${3MVI'
        'tM<_CX~yj*t0);fry9otPy0(L9a-lUk}Cy({~$aGAu*4OI1~zzW*(aw+eWDd>B^*~-nOs9lZafE7SjYp+3WemjBmDOCf$?xMpNNw'
        'Ic7F_OjAzXPydT*w!&R0<-;9hHo%Q+*K$-E(3^*9qKjo1O4fN6mPed%+c<5qIkgIpp6=S;N~U+spK5F462P#i*AZY}2%2zU3IsVc'
        '$Uw20&mveBSi+w++}~gI`Y@<!OX#5Z4?p!}PdBQ<yBL`=19>`JTe5n8X)8P$i!5*PuTJXinNJ3&4A5f(p|7>@CBSWX^_|au*4j|l'
        'JEj=c#}9YyI;qewU5<{t@n0{$;ShyBL^m_{v!4H#yr*K%){22<v!1U_A;>T9vM|TA2j;NfnYts7&Yv+y6r@W1H!N|vBoC4CufP_='
        'GWdxZxU}UAY77V2gB~=AaQm9Gb|4kwWZvN3mxuck3DMX!m*O*mST`B^48pgP%}Gl=vpf#IRT^i*0j<FiRYS-mk$nWN>(n}*1tz+b'
        '>%^IsYF=(HLPQ;O`8bs-C!$V0?;5_rw0eEEtY0R^6-dXld4KDW%aH8i9o4!%52~=~eT$gtu`(*|J1mjwa+MJO4)yyTUorra+l4F+'
        '2e;YJuhU4H=Rb7X297%(1)Rv#+su2d2rm|56LnAf^ISxcD65FnMU%4fXA@?m$Qdw{h>jwdR?`Fkv-7jT<U9d2;Q*Jkm@r9_K<TdX'
        '$tLhsI1ouK@8Q!+6tWgR?e}bJ)A0X`-(B6+P9{a14_a*{+<bZ<+PHWT`RybDt2gO%wZ0b7(k)?_LK%Qa->{RmTE{{S78n>^-(9-z'
        'w-W3=nbD85a52HG0ssMZ`$s0fJCz_3+|ccoX(1|*Y7ytxkZP#i?_&vW-4LoF!Nsn_TUT!qf^}#BKtK`(q0Bm!>9NW#`6+B^gIe-q'
        '7acEmG^|1pn!yPLu7JL%!7V2oBcu<6C;L;=?5pBwb1RMCNlzm{&Dy-^_4yD7>Shy_n9@jf2KQXb@Y>1G4UhWw7t8W_8l)Qoiw{}j'
        '?EP$Kw(Goo{rdg(dXNMdMhuGBc7qUScXkvo@1|jc4#p6W%%BOEi3cfF3glrY5Rd}00moaksje#s6IcNxk`B{ZSOBCdpc5Tda6mJb'
        '6@lg{QUo!Z%Oug7B$K3p;8G;w$+dBE-T2WAsUU{cY-1Z_4j^ht35<k?5X5`!l0tRH8(5M=iM?e<G;ziT>fY+cae)Y8MUapQtcMvn'
        'lGLdbg=;0YK}c%_HH5^2v>_lxg2^E`kShX-D}qS~7aT?=5NO^t*09#x?AZ)ToiO5NnS_w(9ck9Iu5U6+l+?s0T(Wg{Bm;>93nSGk'
        'H?au~R9g~AyW||KX|@#!(n*XePR0hXH)*U01wvv)Hz^xH9i)YI3$_*xb9Z`XIh4CfkgS^VnySYd9H&Mb%4%1skrbA_Hz~Q)j$4@v'
        'fniyiVu+-27?SLi&9`qH%H^HvURX}XV+b5A18pTs*+A5p%Ovb%Hz?;=OiWaY8JyEicPLg{N!ME7+jiGbL7pu&dD+&%=(n?(4w{kL'
        'E-v0O7-Lo&Xf0;6K*WO2C%2^I9K3qx3=PT`DaNs3mi8uX=Qd<slPcB5Ll`N<!j|Qh-nVjf!kKB;Gd0#5tv1^8ZyCn3FEcvcXdNM`'
        'Uai*iopr(8%yEU~;DL%Dj`f_;V%yBAuAy8^+cg6bP2Q6*b=D$r-l=x;tJS#hc=VNa)}?r7GkIZioYLD;V=KB`V5T@UXoX=?i4^M8'
        'a@7`zw=yVn%IniH2RYX6?o7(^<BGb`YD&z?REsN_MREz@@VQNTVVl+%nDG+jz_7B7?fC9962yx&IPOqcUfV1<@eT>9%~qvxI}CZ8'
        'iJ~1m6H{_f=_NVNc5LQ!6zS=Tv#ZRK^<gSbrKBm-&dzaUIELFgikQL9ur0Dr(QyrBNl=$djK#fm!;m<}*$RuqILU}=NU|7_+m^z#'
        'xM7arnIN#Eb8NJ&s@F9nSu`RewNy1^SqshFnx-(Um4&yh+%?hbcNJtY)l9cUF~u10usUX>zAEtpSptbiTu3*UF@!b(ERkUb5Ll2E'
        'NOWx>fG`ZS%V4qq$gGPb2+0tUV1W`y5-#U3(=7#zl0`)%Qa}<A5<z5AK~hCY1hxRSA}uOPMMBvMNkIf+fU-#ioWpQgsGXaV5GE2Z'
        'm4-bqk{EHdoJ*y|fD0nY7({^vL0~K(GDD%Pki_ORkf<s)sZ=A&ti%FHAqD}es3oK^0!j>kAS5<z2Mb!rv1F_&7ieQ71W6*2K4(af'
        'NSR^XsURlx7R9KEHnK$kQ?!aAiJnCSQ{j>pA}Sd;pq3({7^r|P@*<__g=nCI)ImozB%M}C^%VnEB$8Vp5;x2V#1T~~5fEyEC@g|G'
        '4MP=!y0o-b{Wb}VzDUPBn!dd6kn14|ZWsWBNC?0f2w)%r0ESrvVZcDW`pVNn-frnB_>A8<ny&{pBaQC#=-R?yb1!7K&y(Mv&BVoL'
        'nnW8E=@UZA31Ul}JHRt%r_m$m4uhYenX@dw7&;8K#o<d32tb{i1dvc7$rVOH2t*WQDTlxS7#1*8w{W_8cTIG3mzdfsqv5KviT;pr'
        '|DRR;r@5DsQ8!O$YJ!lqz|?(e{e6yhCB8bSF)YKg&6&r|VCx<xY$D;#fC!LDFS)IkgH*nH18ZgT)@~^LlHSM|N}Sx~*QsyYWpdlL'
        '*ZS+2v6;(D`6*9sRSb5OLprQJ1`3T`%%#MnoQ$OXPaWN6vZYT8a}4phnwB@t!7<N=?(+w0Bq(AK3SA%&x?lhhqRE>;t;)}_6)Ah~'
        '{_UzHziG&eT4yYui*31G+q*Q`g_aiFZJ!5KLJ2mtMX2f<Kis_jbr{PZLOWfxwu|G+j&sv+9(kG(19;i&<hj(dS&z@Hipt1)V0Zf('
        '5_CS$E7&=AzD$~+KfiACWuN^{blOaK>SOnM3nVBz_*;UjhxnX_d(~}W&zZs}H77e$q}{MP9Rust{Ma<P!pL&@-LC=jW@dD8nC;{b'
        '%4R`5#&c=9Y>JcgO7X>_fNj0PRyigteLD0j-E$Y)SfyxNXl5X~x1B2pMkn6M!Lxz;q~EX;m)ltA-5ZgJw}ttoCv%i{Ds?=k70-7n'
        '<aA3aq32_&xB1|(I-~|YU~q?4Q3L?}Jz@SMk+PLZZ=qYh+x>F7pDO;0i^W|;j0@9B6}t>{s|m+dt2eNJ7|O0e^Dc2wCad<gPG#BT'
        'HNVc&Wz{$A#^V!srq$1TxlJT-9ZekEk}V+!)hQ^nlu9MET)B|(2{FNISd5AYp-{o$QV^8IPk}-mj`Faeh$JeBO9ZkkrLx$z3brhg'
        'h^11H25~v;?I+;<$F;g&kMEL2w`wRr7uu@dfibsRS-kr6Vo|Qk>cfIEc(qeO?pNFRKluFLPw|}le+nK+F#I<{o(H`!#oB4OySs*n'
        't{HbVvC2^e5lyr%ww>d?FQX?L1Y3PAJ}{5jB%Q>3*Zsy|>#Wp9_n}XWv*dKG|3mN53zYfqeH@P;OEcxXyz4ypRAz2{O8Y<R%r(2)'
        '{(dc`Zvs<uXm0hTB-UbUK~qcN@=<kd8R94P`8yuQx<+Zb-@nc5+r4yrofdtI)@yOnP%!+hY}H;*hjjA|S<}ea!h&!ZfB|-g+40xY'
        'F@;=79i6Hm5N?8Qu_zl{6%IlOn~(%W6CSQBA4;OK(9Xhh?f&M>BJ5VeW@lEnZ3vNMY;$=1thgS(=C|A4&y9bLdEs>MuE%5`Av%~U'
        'x_iF=d-%(lI_%0}gA8V|2Oi>%OCLXl&-i}4rh4}NA|Hd5LtX<BAw!_ua%OZe@mfc$g@?~OiPTQgIrb<!)oi;I$5Hrl(b(U(00b-#'
        'hs&j}=w6ld^Z&NFU$5HV{=N$Vnp~-^K?4y0Kvh0rfT<#h;CmOk5*_+`8zxxz-*ttGc@(^Mp4HJ(wWSg5>dUGc6>)R5TR(y0bAK_@'
        '{U15?o)4HNx-dW0kcR2cBhBq&c$d>BM+Qw+cgT}Xt419}3oeKTP$t(SQ=qdpU}O{xbfI;!c`Q=_BWQgLJcgl}Ffm1l>s1JTLU#mV'
        'A!Jx|(jAx2FpxS~1Dk#s&ShfmctF8yF^-X7Q!<!s9=lMJiV{yA$VolD>UzaVrtOk5$Mx*K)3DXO#1$1O*?z{+Beg_Ne6mRa)|EBk'
        'xt)7uch@X$NcStu7B{BqNSxUa=EQ4R;MW<6)1GvQdDm*PV#GOera0=wsFRxzBu%Bem6!R@H+MuRMucEvYJ;s=)oY2up$g%SwhgSQ'
        '*04lSMyRy0f~csr=}~Wmh#j8IWvr!9#p~gbA`|UU!aN^)vx9G0HxU^PQ?%vW`dX3)A`1ZTo=&#6Cru<I3CiyT3qT~<wgWOy#{0;)'
        'V{Tgl#KCI`2?k~a?RzV}an-CD#S?}ofvA(f?rK6#`PtRkhh--^2Q_9kYc0HC6~)D`083g?7W76kKx{=+PAN9$ByU#EzF1BxtBijw'
        'NzIkHa5Q8#WRp>b%!C5cnK!<sm;-_uAt9DRm`<aSg`o|TDj^t(7o}K)YtijtgvLsym~*lR4RYKT2FX}z5UQ;b6N+*Sh83QyhE)S+'
        '_!-}z9PE%aKuxI8fy=XZDKL{a$#90B2ppDAMr1eFTQy-Y$bO@{gq>tG(x6g6%1rp`flryLnn$*ImBtD^E{f<va<eJH4A@lSkR0Cl'
        'l3OH3FOGTGZ2p@}oak_7=_VOCA(WU6+J*)!45atenzqd8L~gN?^=1f7U>tIk=1{z)LlJ8h6$-;rVj#(zbvsBCl9*h^af0$D?scP7'
        'l+78lG#v&85CsC6Lk$^dT2nPmZi8Ir!{8{b5|U_!S*rsHt?6bGXw3%LOt?*XsGP51(KdZmlZrI9#>*0T+Z}b;qi)Vf+LKi~RC34*'
        'C5RgiSPE*w+RX=yWTt4yxaO#D%UqbLh0PWhPYruGm&S>N1q))sgJ}*zJZcAXW{CqwRGYJo<xHqm8dX4DLSj~Q$xt-`MDr%%2IYWd'
        'l4`h7mPaP_D%DN3(oU#@#K#n5Nob4B!(?S(M9CL26C%h#NB}5_lp{6Pp)ZY0GHbnKG&Ns>oFMASw=Ehv(NZkYRU(C@rHP$B^7teU'
        'ggKClk=c`C`8B|3)4?JzQ9)tScJCNt4Pt<yH9AV0wGA1stKjCx0@|V7fqKzQD%n=U4JS3t(?m34!-oncb4QzZW+x6y2WpzI%349%'
        '^NGbTN}L!ORO3}?u)|>uS(^(K8>%LCFijg|4N}myO)i5}HM$L58XX2r6`C{fkT6{wQ$*=MUE)fI78@~66;M*IcFBY=;_6d`<W1R^'
        'SC^Kty)5p~r~H$u@@YZAoWd4?!g&^$9neNXplc5ao!4fE9_}lLqSId0rxM#M9_obd(86QhD*7u%T1sh?&w0w#%4B?-X^c{w>A{fR'
        'TiT)4+0RB<K~A>H_Aut%d$=9*zgZ25BZQJE)>P6;iKM4fScaZ{)RIZ(2-zg$swAq1u9$}1mw(yn?q;Z(u!iY8uY4pLi_G0*Oie>t'
        '5=eG2IQX2r#Kd4bP%`XVEX;7Y&Qi;}uA;i@sUT`65#pWiYsBn_1WC{+s8ocdK%LStgsN1jBvvI$6u6qOM9HgWV;DqD>$^jB2KbHa'
        'AONNa81XXK0VKmu2gd}zrrB`yWjQ>WJ9j#EM1>MjCReY%huY@u*P2JFtA$}j43Z$C!cI95C22q`98?Wkbx8FUic=8oO{x$QYEYv='
        '8YV#EW)xX%4=C(*2?m6lkitoyAe}8bwn-s<J%SDnC9n!X8X}Q{6e_J-lMaMcQmmw@*boXel*jbGwg5xTr;Bvkf{b>mWJHHU3c*!a'
        'ca0QLPcX8oAgTf=iZDfxk<j8HVP)%dQb;Qx+a<EZDk7<fjSVK1Es~HzAgG8Sq9QT~F;XZ*RFtSlU6M&AP=jown@uE|zzd54Na{+E'
        'z=VNpLO~3fWwuF{A!@YKq`MHbZZU!>in|j;OA8WjWQk}tj@?|}B=k<DNP#5{DN58}gfvX&7Ieo$O!n>ZIi}WHVI+4FcMardrCr!)'
        'r)0${B`{+mGZ>VW1yNLrm|~=xi7M@q%%dS~lE}qeS=5gGfU1>MDk`SROexA}+-UzTB$$cOH)9Z~MJl9|38JPmNYsZ^mPDe(l6HqO'
        '!Ws}n3HD!Rc!czW!5O-IS+vyQW!ZxF4ZI}W6cQv^2qOr@V8%$GsK7=*N4OCgX;~;D3Y8SKZCOlIVKG&S6;f6qlRE>qULM9+H{DGs'
        'z<0-mk;3fV)g+j*6@s-nMkOax7%;4)MN(4IrCO6}-OzIzcl-1v0Y(r~M2CpZ;)#?bB9H}*wkngM;i^bDSek*d$s{z)krqxRMa3Bf'
        'uvLatT(agRvLR8Ws)AKUC=fdY2(q@+#gt;PqLxxny_<k+)5`Ra+>#i-uXnv`x<Xf}r9vuJK;yKsN~);C8cLEfK@xT;8+I~DH-Obi'
        '1IOO}7Z(kQ4S*`bP7ONf+`BH~7IpIHJ^pytHCu`}?^K%@t+R~hJC~+3(uXTrV(CuDdkLOAblYAUU~!5od)F8<T5+kxFFRh)jW=0T'
        'AB!q#q^KR}{uxPN2pA+Jw&@`uYV0%Ib=8&+&)t~JD>DrXpkuSOtdB($K2a^1jG-`9g;6vyzA-)twW}e?>FB+XP)*sBJX*Vh5GBHS'
        'MwFMeT{Ri0)4m6BlUK{%44KNrWGlurf!<M+vyE<m>(PlXaZHByI_t?ccAGj%b*fh~WQokM(PU35qZr(Y)<clNDko7RX~w{+fCLgm'
        'A|!)gU_x@q=%8y-Oj}ixiYsE;J6Xp$!dP&zCKJbPq&XojUWk=9*J4d<f-uT47cL}DcX&S?^xm25{|t9reFX2f8v8i(udYojr5H**'
        '3f7A{tuhwHlvvud7);olc**$hxnj)?L(s=fkrs4Q@UrQ9@w&h6oZE_Ud^&VbNNHipf!UixM2Qg*7sB|w{?~VyiP?9Peg{!3nDSR1'
        'M?bgSbbcKZO-9rFxl^w$DqA)x?UNilx3nvV;OKqtaht!VE-LZo!$GsOW%Btr6dGHe(^Bb8sET&IhqBWM^{BPQ*(~koV|9IA0klsH'
        ')R62z1JOkC^ivB5L9IkE*h!z%SnTrGtUeMZCX$!C1`q&(v>=n?RFWDho+#UJ=QZYT0v=%W9O$wRo1}E;x{_k<L_KUdQ<R5zB<D(C'
        'L72}Iwa)+^DLiGvc&MuNYNFKQO{59mZM5h+1UF4I5^|D=0ti$_F{v3MQG^hsL6oXYnJlRiRier&5lK>z*&`W1*`{rQL&v+_mPEB='
        'K@tEJi(nSHPy+IIi^MWAVP~12f42Jf{mJLnnihcyVbc+n(Qlt<P{eNGJe{h-nrdpI?x$BpWF<$P>8bO3{b*vf_uppz<-2}W7+-^#'
        'm!D@@KfToz=s+-FBNqh-I?Tr>ThNg7?+JX<Fv9vB+$plnGUYc65;+bhpZ?9g-K;iCVd4Oc@n50d_@4~<-$T^!Ur+A&Yn_--lqw!u'
        '+5h9Z@OiYG_o+fC!=VMCg0bpRRaASJ@ar5UWBFNIw;v(;A&g<Mz|MgKAsGEQT#G&B-ro_yrjnA|bFmOm+G_24XoSpQ8xRtp7{VBY'
        '0WBEss73)79zl4zJDW#C?ii`7ZG>z$zVE+9%b(Xl0j0~aj-xc}cX6+j@&CWi>E-O~CNi4CY?kmOVpnP@7Lyi93RY;>YLhYMFS?({'
        'jmw=vBXsT2*>gN)!=OTK^jbnfl0_+9FQ?Ds=a~Bi=RKg4&YoDa%9<C0QzB~cd;`chd$Y;jLE~TQ$3yHDRCmhlJVE4<<YxW}5*KZl'
        '@D!?(NL5l}XxE4sgkT7!ErKAsEwPlbX-zx8>hUD;7h6xG>dsLs2~Zf_!7zYh1Hf(%(&j6fp)b=lgJxeWjYm<mb2y9jYrflH+KpTG'
        'uWqSu3J{6wUp&-3D4z3Q7thp&$r3=rDD@7vlI>Sxu66faoyvQY`@U9YhYQ?_jGAau0e1s-uGFqqLe{nydlQ)FHwH0Pj?#^IZ;^Kj'
        '^^RaJ+V#pIf<Lw7e}CtGr}}=I|2>D>e~-a<|6TDuq<zEkLo4Ib>8^Th^Ur!cUR=`{c2j77j?WSXUyaP)IR1ZcuN=Ev?u%gY`@-ye'
        '(!Xy!PXC4e)aE{(`;64=AH#j)hLz*Hl@HeX!lQP{Z}!+&v=0LtB8%;t*^IB2T|xBjNLSk3XJ*e|6yGBkI&>oM>HhTKvYLnh0SR=r'
        'g=06M00tE2;=@C&Mr{S3GMhk)!<JpG^YcIP_8LBZUonmEqN}g}x7Z%)t8p%_?G)%4ocKwe&x}AEcR`Q<M+^n|LP}ZT<ft}X%PUkN'
        'GrGfMyV;h_MXqC2Y-bTtJln<@?}Qx(WFK`y?%hxV&WI3z@2BKKX(*=>+kHF04yZ=*00LS{H(9#h!jo|?sgcLINk&Fi;45+C2cfAL'
        'buIvrM?4Vp?=Q{Q-aI=(JMr_$5-r75cGi<EOs)w}sM?By*t_t7FE8=VN#>IJT-t}UAVcRdtPk;|bTC=Dwvu<ydI2X+uxl6y0&oBm'
        '0QkoQ$;bA9FH)IjGJds&f!30_MI9sC%6tAcZ<2e=F>hJ2&1G5P&X#q4RtE?MApnFh0Xk8@ORM;clHU3|&c9;D3<0$=Fsm(%YK)AD'
        're(n)<J|ub4E_f1PkVcUc7wc6>+hZ)&#ds?T~sonS}m=zEMl!F#!7pRQ9cav6gd~Z+Kl}V1-?4E?axZed*hyA|6-zjo;)m;QxmnV'
        'm}4IXPOGd?!Zdx#!b&XGcCcm?KLF?&5{!2a?yzr-Bldl2B1$1q&aYeg#^&FlT%D%&u#Wq3=f<Z2M$6+*!icy^|7gFj(>-&J(`)H`'
        '?3<{*=CHVkMeeiHFUlP1b$24l7L}7p2_jGZx;nm87tvw*S{^hi{f;0(l0NT#C_x_^*3$%Kho*|>#hUYVI<MRtuJ6LP6<V7iXv<0I'
        '*vC><sOz5cw6xhrxq3e=ej9e)sC8JtLXZ!CMxcXK5J|4w)Gb<#075dhBlap^eYSkB3j_cH2!VhKn}>(c;=0~B@D}KJG3o}mgkO;$'
        '6fE%x38)03nMr_wj0(X2R-ryol4^Y?i0?nQ{k<Q3Z|LjvUN^b)yWD&e-7>O!b+z#JRmNqcZK+kU1ypJ_<&<KoWeWnKB?=U(s-z?e'
        '#3V`*VgB4MbJp4pQ>@wfOYWJ6yXvpJE;q}%DGA&OV;!Z=`Fp>aMO22=_q$X6w`vc0>{DqhZP?&H2t<9}NM}7oZ+MaaW*jN4tUuM1'
        'Dq?@eQ2U7Ck>57ffAM!DQ-ui+fgMFaLRx4!F+o`-Q(1TLAv6F2H2?qq{r~=C`JCVX_rL$4!1b^H05Slvo1-k({01w}uvp2!0%rn%'
        'Ts09)O&I`W8Z-c805lo{Pf!gFGy$Lh0iXep4FCqn)b$%t1_2Eingb@7Oqyf>VHz~RCIFa0p^z~$0KfnyCQJmtO$aauXvEMNG{R)l'
        'AOi@|rU5Vn!VL_8iI4^W0WmUQCIV;@A|RrAYH2++AE`8G27#u49#GKJ)YHlVga(WgKr{nJngDtysiu$AKs3qfFd^a$Fi;8?t`mh~'
        '7y{4rtORLV(&E{}cJSbUZ#F>+tTUB3D7V70u{q1uc#ea*!=INe0}m^PLTeW#Rsy!JPd#-467g(cHfq>2u8}E~&Ndt`TXE@ZBdzQ4'
        'Vv`A=Y=GMeJ2GY%8)HgVi-r{{5F|rEJ9tGOiCqsGlxCD<*yvipE1DJTO_pWkV4+uKq%9k3w3-OLir11tP=?UG1_rME=QSX@ri81)'
        'g)B4J0o-*EkR0}exGf^~mkfr-)5tdE#?PJ0)7+H<PapTd`SD}No0rt<wnhSkoCuFnkQLj`ZEWIFjkjg@Qd@B18*oxs?u(v%MQRlq'
        'P*9{4BwQVn0X6@5`W`QP)6{a#SJitH&f`HJasD!YLV6G&qt5sCFDt{|z%G>9cC)x`oOol#(LYGh4Yc;I6KsE6dC#)k)nCKoVCUv?'
        'ZTqsw)-#I28j$MmgP_jCwy?~zcQ=iURME%Krb9K46hPcNTx;OuFx|61kB?JVS9_UpfsFYL2{hOh&G}~4h8h^q(TA~7ohd<*&v~4N'
        'yn)|~1j?5jtx7Vk5lw6+!OSVkt^7)XdpOThR-9XSRqNRi4keAGHjap4O`A#OLXfS{M8)$n89-N)HEtX+jaw=;w^owXd>i$}5pq9f'
        'U64Uzm&$@NT2MnFEQVrfa@)$%9NBAFaL6D4l{9$fzXzhF5T$AfrxKFXpe&_E3#5$!B))FSYGM>40$>N}AV1>nNT&)C4*motfB'
    ),
)

DINO_SCAN_FILES = OMNI_TOOL_FILES

# Replace the older Dino Scan-only buff change with the supplied all-tools
# variant while retaining the verified original and the other Scanner files.
ALL_TOOLS_FILES = tuple(
    (relative, original_hash, BUFF_ALL_TOOLS_SHA256, BUFF_ALL_TOOLS_PATCH)
    if relative == BUFF_RELATIVE_PATH and original_hash == BUFF_ORIGINAL_SHA256
    else (relative, original_hash, modified_hash, patch)
    for relative, original_hash, modified_hash, patch in DINO_SCAN_FILES
)

# Recognise the previous Nexora Dino Scan package so an existing installation
# can still be restored cleanly before the new all-tools version is applied.
LEGACY_OMNI_TOOL_HASHES = {
    'ShooterGame/Content/Mods/3461528683/Items/OmniTool/BP_OmniTool.uasset':
        '69e949bcdd57bb0daf8b039ac940c57e6b750eca4c83775fa9c6bcef1b0e93c6',
    BUFF_RELATIVE_PATH:
        'f05948c53bf9dd62a1021618166ffd1c52839b6c0d09284ce2ac0f223a73df01',
    'ShooterGame/Content/Mods/3461528683/_Widgets/Widget_DinoScanner.uasset':
        'c78088bbf25414f4aeeab39f4210d5a274bd8491ba0e43af042292d45d0045b3',
}


def digest(path):
    with Path(path).open('rb') as source:
        return hashlib.file_digest(source, 'sha256').hexdigest()


def _offtin(value):
    if len(value) != 8:
        raise ValueError('The embedded patch is incomplete.')
    number = value[7] & 0x7f
    for index in range(6, -1, -1):
        number = number * 256 + value[index]
    return -number if value[7] & 0x80 else number


def _apply_bsdiff(original, encoded_patch):
    patch = base64.b85decode(encoded_patch.encode('ascii'))
    if len(patch) < 32 or patch[:8] != b'BSDIFF40':
        raise ValueError('The embedded Omni Tool patch is invalid.')
    control_length = _offtin(patch[8:16])
    diff_length = _offtin(patch[16:24])
    new_size = _offtin(patch[24:32])
    if control_length < 0 or diff_length < 0 or new_size < 0:
        raise ValueError('The embedded Omni Tool patch has invalid sizes.')
    control_end = 32 + control_length
    diff_end = control_end + diff_length
    if diff_end > len(patch):
        raise ValueError('The embedded Omni Tool patch is truncated.')
    control = bz2.decompress(patch[32:control_end])
    difference = bz2.decompress(patch[control_end:diff_end])
    extra = bz2.decompress(patch[diff_end:])

    result = bytearray(new_size)
    old_position = new_position = control_position = diff_position = extra_position = 0
    while new_position < new_size:
        if control_position + 24 > len(control):
            raise ValueError('The embedded Omni Tool patch ended unexpectedly.')
        add_length = _offtin(control[control_position:control_position + 8])
        copy_length = _offtin(control[control_position + 8:control_position + 16])
        seek_length = _offtin(control[control_position + 16:control_position + 24])
        control_position += 24
        if add_length < 0 or copy_length < 0:
            raise ValueError('The embedded Omni Tool patch contains an invalid operation.')
        if new_position + add_length > new_size or diff_position + add_length > len(difference):
            raise ValueError('The embedded Omni Tool patch writes past the target file.')
        for offset in range(add_length):
            old_index = old_position + offset
            old_byte = original[old_index] if 0 <= old_index < len(original) else 0
            result[new_position + offset] = (difference[diff_position + offset] + old_byte) & 0xff
        new_position += add_length
        old_position += add_length
        diff_position += add_length
        if new_position + copy_length > new_size or extra_position + copy_length > len(extra):
            raise ValueError('The embedded Omni Tool patch has invalid extra data.')
        result[new_position:new_position + copy_length] = extra[extra_position:extra_position + copy_length]
        new_position += copy_length
        extra_position += copy_length
        old_position += seek_length
    return bytes(result)


def _files_for_variant(variant):
    if variant == 'dino_scan':
        return DINO_SCAN_FILES
    if variant == 'all_tools':
        return ALL_TOOLS_FILES
    raise ValueError('Unknown Omni Tool option: ' + str(variant))


def _targets(root, files):
    root = Path(root)
    return [(root / Path(relative), relative, original_hash, modified_hash, patch)
            for relative, original_hash, modified_hash, patch in files]


def _backup_file(backup_root, relative):
    return Path(backup_root) / 'files' / Path(relative)


def _backup_complete(backup_root, files):
    manifest = Path(backup_root) / 'restore.json'
    if not manifest.is_file():
        return False
    for _relative, original_hash, _modified_hash, _patch in files:
        backup = _backup_file(backup_root, _relative)
        if not backup.is_file() or digest(backup) != original_hash:
            return False
    return True


def state(root, backup_root, variant='dino_scan'):
    if root is None:
        return 'ark_missing'
    files = _files_for_variant(variant)
    states = []
    current_hashes = {}
    for target, _relative, original_hash, modified_hash, _patch in _targets(root, files):
        if not target.is_file():
            states.append('missing')
            continue
        current = digest(target)
        current_hashes[_relative] = current
        if current == original_hash:
            states.append('original')
        elif current == modified_hash:
            states.append('applied')
        else:
            states.append('different')
    if states and all(value == 'original' for value in states):
        return 'original'
    if states and all(value == 'applied' for value in states):
        return 'applied' if _backup_complete(backup_root, files) else 'restore_missing'
    if 'missing' in states:
        return 'missing'
    return 'different'


def _atomic_write(target, data):
    target = Path(target)
    temporary = target.with_name(target.name + '.nexora-tmp')
    try:
        temporary.write_bytes(data)
        os.replace(temporary, target)
    finally:
        try:
            temporary.unlink(missing_ok=True)
        except OSError:
            pass


def apply_feature(root, backup_root, variant='dino_scan'):
    root, backup_root = Path(root), Path(backup_root)
    files = _files_for_variant(variant)
    if state(root, backup_root, variant) != 'original':
        raise RuntimeError('The installed Omni Tool files are not the supported originals.')
    prepared = []
    for target, relative, original_hash, modified_hash, encoded_patch in _targets(root, files):
        original = target.read_bytes()
        if hashlib.sha256(original).hexdigest() != original_hash:
            raise RuntimeError('The installed file changed during validation: ' + relative)
        modified = _apply_bsdiff(original, encoded_patch)
        if hashlib.sha256(modified).hexdigest() != modified_hash:
            raise RuntimeError('Nexora could not verify its embedded change for ' + relative)
        prepared.append((target, relative, original_hash, modified_hash, original, modified))

    backup_root.mkdir(parents=True, exist_ok=True)
    for _target, relative, original_hash, _modified_hash, original, _modified in prepared:
        backup = _backup_file(backup_root, relative)
        backup.parent.mkdir(parents=True, exist_ok=True)
        if backup.is_file():
            if digest(backup) != original_hash:
                raise RuntimeError('The existing Nexora backup is not the expected original: ' + relative)
        else:
            backup.write_bytes(original)
    manifest = {
        'version': 1,
        'feature': 'omni_tool_' + variant,
        'files': [{'path': relative, 'original_sha256': original_hash,
                   'applied_sha256': modified_hash}
                  for _target, relative, original_hash, modified_hash, _original, _modified in prepared],
    }
    (backup_root / 'restore.json').write_text(json.dumps(manifest, indent=2), encoding='utf-8')

    changed = []
    try:
        for target, relative, original_hash, modified_hash, _original, modified in prepared:
            if digest(target) != original_hash:
                raise RuntimeError('The installed file changed before Nexora could apply it: ' + relative)
            _atomic_write(target, modified)
            changed.append((target, relative))
            if digest(target) != modified_hash:
                raise RuntimeError('Post-change verification failed: ' + relative)
    except Exception:
        for target, relative in reversed(changed):
            backup = _backup_file(backup_root, relative)
            if backup.is_file():
                try:
                    _atomic_write(target, backup.read_bytes())
                except OSError:
                    pass
        raise
    if variant == 'all_tools':
        return 'All Tools applied. All supported Omni Tool options are ready.'
    return 'Dino Scanner applied. Choose Scanner from the Omni Tool.'


def restore_feature(root, backup_root, variant='dino_scan'):
    root, backup_root = Path(root), Path(backup_root)
    files = _files_for_variant(variant)
    current_state = state(root, backup_root, variant)
    if current_state != 'applied':
        raise RuntimeError('A complete verified Nexora restore point was not found.')
    current_files = []
    for target, relative, original_hash, modified_hash, _patch in _targets(root, files):
        current = target.read_bytes()
        expected_hash = modified_hash
        if hashlib.sha256(current).hexdigest() != expected_hash:
            raise RuntimeError('The installed file changed after Nexora applied it: ' + relative)
        original = _backup_file(backup_root, relative).read_bytes()
        if hashlib.sha256(original).hexdigest() != original_hash:
            raise RuntimeError('The Nexora restore copy is no longer valid: ' + relative)
        current_files.append((target, relative, expected_hash, original_hash, current, original))
    changed = []
    try:
        for target, relative, _modified_hash, original_hash, _current, original in current_files:
            _atomic_write(target, original)
            changed.append((target, _current))
            if digest(target) != original_hash:
                raise RuntimeError('Restore verification failed: ' + relative)
    except Exception:
        for target, modified in reversed(changed):
            try:
                _atomic_write(target, modified)
            except OSError:
                pass
        raise
    return 'Original Omni Tool files restored.'

