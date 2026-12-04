# Fixture real: simulacros de Gemini (Estadística Matemática, 2026-12-01)
<!-- Recorte textual de SIMULACROS.md generado por Gemini. Cubre los formatos reales:
     cuantiles t, chi2, z, Phi y F (f_{a,b; p}); P_{p=x}(S >= k) binomial; F_S(k; mu) Poisson;
     P(chi^2_(df) <= x). Error conocido: P_{p=0.2105}(S >= 10) y P_{p=0.6138}(S <= 10) no valen
     0.025 (colas reales 0.0244 y 0.0247; Clopper-Pearson exacto 0.2113 y 0.6133). Los 6
     cuantiles F son correctos. -->

## Simulacro 1

### Pregunta 3 (16 puntos)

Para evaluar si la altitud afecta la capacidad aeróbica de atletas de alto rendimiento, se midió el consumo máximo de oxígeno a $n = 13$ atletas tanto a $2000$ m de altitud ($X_i$) como a nivel del mar ($Y_i$). Para cada atleta $i \in \{1, \dots, 13\}$ se calculó la diferencia $D_i = X_i - Y_i$, obteniéndose:
$$\bar{d} = -4.20, \qquad s_D = 2.60.$$

(Use los cuantiles $t_{12; 0.95} = 1.7823$, $t_{12; 0.975} = 2.1788$ y $\chi^2_{12; 0.025} = 4.4038$, $\chi^2_{12; 0.975} = 23.3367$).

(a) Explique por qué en este diseño experimental **no** es válido utilizar la fórmula de dos muestras independientes con varianza combinada $S_p^2$, enuncie los supuestos sobre las diferencias $D_1, \dots, D_{13}$ y construya un intervalo de confianza bilateral del $95\%$ para la diferencia media $\mu_D = \mu_X - \mu_Y$.

(b) Con base en el intervalo del inciso (a), ¿existe evidencia al $95\%$ de confianza de que el rendimiento aeróbico difiere entre ambas altitudes? ¿Cuál sería el límite superior de un intervalo de confianza **unilateral superior** del $95\%$ para $\mu_D$?

(c) Construya un intervalo de confianza del $95\%$ para la varianza de las diferencias $\sigma_D^2 = \sigma_X^2 + \sigma_Y^2 - 2\text{Cov}(X, Y)$.

### Pregunta 5 (16 puntos)

Se tienen dos muestras aleatorias independientes provenientes de poblaciones exponenciales: $X_1, \dots, X_n \sim \text{Exp}(\theta)$ (con densidad $\theta e^{-\theta x}\mathbf{1}_{x>0}$) y $Y_1, \dots, Y_m \sim \text{Exp}(\mu)$ (con densidad $\mu e^{-\mu y}\mathbf{1}_{y>0}$), donde $\theta > 0$ y $\mu > 0$ son desconocidos. Se desea contrastar:
$$H_0: \theta = \mu \qquad \text{vs} \qquad H_1: \theta \ne \mu.$$

(a) Deduzca el cociente de verosimilitudes generalizado $\lambda_{\text{Gen}}(\underline{x}, \underline{y})$ y demuestre que es función únicamente del estadístico $T(\underline{X}, \underline{Y}) = \frac{\sum_{i=1}^n X_i}{\sum_{i=1}^n X_i + \sum_{j=1}^m Y_j}$, de modo que la región de rechazo es de la forma $\{T \le c_1 \text{ o } T \ge c_2\}$.

(b) Demuestre que bajo $H_0$, el estadístico $F = \frac{\bar{X}}{\bar{Y}} = \frac{m}{n}\frac{T}{1-T}$ sigue una distribución $F_{(2n, 2m)}$ (o equivalentemente $T \sim \text{Beta}(n, m)$).

(c) Si $n = 10, m = 15$, y se observa $\bar{x} = 6.30$ y $\bar{y} = 2.50$, contraste $H_0: \theta = \mu$ vs $H_1: \theta \ne \mu$ al nivel $\alpha = 0.05$ usando los cuantiles $f_{20,30; 0.975} = 2.1952$ y $f_{30,20; 0.975} = 2.3486$.

## Simulacro 2

### Pregunta 5 (16 puntos)

Se comparan dos catalizadores químicos (Grupo 1 y Grupo 2) midiendo el rendimiento del proceso. Se asignaron aleatoriamente $n_1 = 8$ lotes al Catalizador 1 y $n_2 = 8$ lotes al Catalizador 2, obteniéndose:
- **Catalizador 1:** $n_1 = 8$, $\bar{x}_1 = 84.50$, $s_1^2 = 1.80$.
- **Catalizador 2:** $n_2 = 8$, $\bar{x}_2 = 82.10$, $s_2^2 = 1.20$.

(Use los cuantiles $t_{14; 0.95} = 1.7613$, $t_{14; 0.975} = 2.1448$, $f_{7,7; 0.95} = 3.7870$ y $f_{7,7; 0.975} = 4.9949$).

(a) Construya un intervalo de confianza del $95\%$ para la diferencia de medias $\mu_1 - \mu_2$ suponiendo que las varianzas poblacionales son iguales ($\sigma_1^2 = \sigma_2^2$). Enuncie todos los supuestos requeridos y concluya si existe diferencia significativa entre los catalizadores.

(b) Construya un intervalo de confianza del $95\%$ para el cociente de varianzas $\sigma_1^2/\sigma_2^2$. Con base en este intervalo, ¿es razonable el supuesto de igualdad de varianzas utilizado en (a)?

(c) Si en lugar de 16 lotes independientes se hubieran dividido 8 lotes de materia prima en dos mitades para aplicar ambos catalizadores a cada lote, explique sin cálculos qué cantidad pivotal e intervalo se debería utilizar y cómo cambiarían los grados de libertad.

## Simulacro 3

### Pregunta 3 (16 puntos)

Sea $X_1, \dots, X_8$ una muestra aleatoria de tamaño $n = 8$ proveniente de una población $\text{Poisson}(\lambda)$, con $\lambda > 0$ desconocido. Se observa una suma total $S = \sum_{i=1}^8 X_i = 6$ (por lo que $\bar{x} = 0.75$).

(a) Utilizando el método de inversión de la distribución acumulada del estadístico suficiente $S \sim \text{Poisson}(8\lambda)$, obtenga un intervalo de confianza exacto del $95\%$ para $\lambda$. Apóyese en los siguientes valores de la función de distribución acumulada $F_S(k; \mu)$ de una variable $S \sim \text{Poisson}(\mu)$:
$$F_S(5; 2.2019) = 0.975, \qquad F_S(6; 13.0595) = 0.025.$$

(b) Utilizando la cantidad pivotal asintótica $Q_n = \frac{\bar{X} - \lambda}{\sqrt{\lambda / n}} \xrightarrow{d} \mathcal{N}(0,1)$ (sin reemplazar $\lambda$ en el denominador), despeje $\lambda$ de la desigualdad cuadrática $|Q_n| \le z_{1-\alpha/2}$ y calcule el intervalo aproximado del $95\%$ para $\lambda$ ($z_{0.975} = 1.9600$).

(c) A partir del intervalo exacto del inciso (a), reporte un intervalo de confianza del $95\%$ para la probabilidad de observar cero eventos en una unidad muestral, $\tau(\lambda) = \mathbb{P}_\lambda(X_1 = 0) = e^{-\lambda}$.

## Simulacro 4

### Pregunta 1 (20 puntos)

Sea $X_1, \dots, X_{25}$ una muestra aleatoria de una población $\text{Bernoulli}(p)$, donde $p \in (0,1)$ es desconocido. Se observa una suma $S = \sum_{i=1}^{25} X_i = 10$ (de modo que $\hat{p} = 0.40$).

(a) Explique cómo se construye el intervalo de confianza exacto del $95\%$ para $p$ mediante el método de inversión de la distribución acumulada del estadístico suficiente $S \sim \text{Bin}(25, p)$, demostrando si $F_S(s; p)$ es creciente o decreciente respecto a $p$, y determine $(p_L, p_U)$ sabiendo que $\mathbb{P}_{p=0.2105}(S \ge 10) = 0.025$ y $\mathbb{P}_{p=0.6138}(S \le 10) = 0.025$.

(b) Deduzca algebraicamente y calcule numéricamente al $95\%$ de confianza ($z_{0.975} = 1.9600$): (i) el intervalo aproximado de Wald (reemplazando $p$ por $\hat{p}$ en la varianza) y (ii) el intervalo aproximado de Wilson (despejando $p$ de la desigualdad cuadrática $\left|\frac{\hat{p}-p}{\sqrt{p(1-p)/n}}\right| \le z_{1-\alpha/2}$).

(c) A partir del intervalo de Wilson obtenido en (b), construya un intervalo de confianza del $95\%$ para los momios $\tau(p) = \frac{p}{1-p}$.

### Pregunta 2 (16 puntos)

Sea $X_1, \dots, X_n$ ($n \ge 2$) una muestra aleatoria de una población $\text{Poisson}(\lambda)$, con $\lambda > 0$ desconocido. Se desea estimar la probabilidad de observar a lo más un evento:
$$\tau(\lambda) = \mathbb{P}_\lambda(X_1 \le 1) = (1 + \lambda)e^{-\lambda}.$$

(a) Obtenga el EMV de $\tau(\lambda)$ y la Cota Inferior de Cramér-Rao (CICR) para estimadores insesgados de $\tau(\lambda)$.

(b) Proponga un estimador insesgado $T(X_1)$ de $\tau(\lambda)$ basado únicamente en la primera observación $X_1$.

(c) Demuestre que la distribución condicional de $X_1$ dada la suma suficiente $S = \sum_{i=1}^n X_i = s$ es $\text{Bin}\left(s, \frac{1}{n}\right)$.

(d) Aplique el Teorema de Rao-Blackwell a $T(X_1)$ usando $S = \sum_{i=1}^n X_i$ para obtener el estimador insesgado mejorado $\tilde{\tau}(S)$. ¿Alcanza algún estimador insesgado la CICR del inciso (a)?

### Pregunta 3 (16 puntos)

En un estudio de control de calidad sobre microprocesadores se desea probar si la proporción $p$ de chips que superan una prueba de estrés térmico es mayor al estándar histórico $p_0 = 0.50$. Para ello se toma una muestra aleatoria $X_1, \dots, X_n \sim \text{Bernoulli}(p)$ de tamaño $n = 400$, observándose $\sum_{i=1}^{400} x_i = 224$ chips aprobados.

(a) Plantee las hipótesis nula y alternativa en términos de $p$.

(b) Utilizando las propiedades asintóticas del EMV $\hat{p} = \bar{X}$ (o el Teorema Central del Límite), demuestre cuál es la distribución asintótica bajo $H_0: p = p_0$ del estadístico de prueba:
$$Z = \frac{\hat{p} - p_0}{\sqrt{p_0(1 - p_0)/n}}.$$

(c) Calcule el valor observado $z_{\text{obs}}$, obtenga el valor p (p-value) de la prueba y concluya al nivel de significancia $\alpha = 0.01$ (use $\Phi(-2.40) = 0.00820$).

### Pregunta 4 (16 puntos)

Responda de forma breve, clara y concisa cada uno de los siguientes incisos conceptuales:

(a) Defina formalmente los conceptos de *estadístico*, *estimador*, *estadístico suficiente minimal* y *cantidad pivotal*, indicando qué puede y qué no puede depender del parámetro desconocido $\theta$ en cada uno.

(b) Enuncie el principio de invarianza para estimadores de máxima verosimilitud y explique (o dé un contraejemplo simple) por qué la propiedad de ser insesgado y la propiedad de ser UMVUE en general **no** son invariantes bajo transformaciones no lineales $\tau(\theta)$.

(c) Sea $Z_1, \dots, Z_8$ una muestra aleatoria de una población $\mathcal{N}(0,1)$. Construya explícitamente a partir de estas variables: (i) una variable aleatoria con distribución $t_{(6)}$ y (ii) una variable aleatoria con distribución $F_{(2,6)}$.

### Pregunta 5 (16 puntos)

Sea $X$ una sola observación de una variable aleatoria discreta con soporte $\{1, 2, 3, 4, 5\}$ cuya distribución de probabilidad bajo $H_0: \theta = \theta_0$ y bajo $H_1: \theta = \theta_1$ está dada por la siguiente tabla:

| $x$ | $1$ | $2$ | $3$ | $4$ | $5$ |
|---|---|---|---|---|---|
| $f(x;\theta_0)$ | $0.02$ | $0.03$ | $0.05$ | $0.10$ | $0.80$ |
| $f(x;\theta_1)$ | $0.12$ | $0.15$ | $0.15$ | $0.18$ | $0.40$ |

(a) Calcule el cociente de verosimilitudes de Neyman-Pearson $\lambda_{NP}(x) = \frac{f(x;\theta_0)}{f(x;\theta_1)}$ para cada $x \in \{1, 2, 3, 4, 5\}$ y ordene los puntos muestrales de mayor a menor prioridad para entrar en la región crítica más potente.

(b) Utilizando el Lema de Neyman-Pearson, determine la región crítica más potente $\mathcal{C}^*$ de tamaño exacto $\alpha = 0.05$ para contrastar $H_0: \theta = \theta_0$ vs $H_1: \theta = \theta_1$.

(c) Calcule la potencia $\pi(\theta_1)$ y el tamaño del Error Tipo II $\beta(\theta_1)$ de la prueba encontrada en (b). ¿Qué tamaño $\alpha$ y qué potencia tendría la prueba si ampliáramos la región crítica para incluir también al punto $x = 3$?

### Pregunta 6 (16 puntos)

Sea $X_1, \dots, X_n$ una muestra aleatoria de una población Exponencial desplazada con densidad:
$$f(x;\theta) = \exp\{-(x - \theta)\}\mathbf{1}_{x \in (\theta, \infty)}, \quad \theta \in \mathbb{R}.$$

(a) Encuentre la distribución exacta del mínimo muestral $T(\underline{X}) = X_{(1)} = \min\{X_1, \dots, X_n\}$.

(b) Usando **exclusivamente la definición alternativa de suficiencia** (el cociente $f_{\underline{X}}(\underline{x};\theta)/f_T(t;\theta)$), demuestre que $T(\underline{X}) = X_{(1)}$ es un estadístico suficiente para $\theta$.

(c) Verifique el resultado anterior aplicando el Teorema de Factorización de Neyman (usando la identidad $\prod_{i=1}^n \mathbf{1}_{\{x_i > \theta\}} = \mathbf{1}_{\{x_{(1)} > \theta\}}$).

## Simulacro 5

### Pregunta 1 (20 puntos)

Sea $X_1, \dots, X_n$ una muestra aleatoria de una población con distribución $\text{Exp}(1/\theta)$, es decir, con densidad $f(x;\theta) = \frac{1}{\theta}e^{-x/\theta}\mathbf{1}_{x>0}$, donde $\theta > 0$ es la media poblacional.

(a) Utilizando el Lema de Neyman-Pearson, obtenga la prueba más potente de tamaño $\alpha$ para contrastar las hipótesis simples $H_0: \theta = \theta_0$ vs $H_1: \theta = \theta_1$ (donde $\theta_1 > \theta_0$), expresando la región crítica $\mathcal{C}^*$ en términos del estadístico $T = \sum_{i=1}^n X_i$ y del cuantil correspondiente de la distribución $\chi^2_{(2n)}$.

(b) Argumente por qué la prueba obtenida en (a) es Uniformemente Más Potente (UMP) de tamaño $\alpha$ para contrastar $H_0: \theta \le \theta_0$ vs $H_1: \theta > \theta_0$, y explique si existe o no una prueba UMP para la alternativa bilateral $H_0: \theta = \theta_0$ vs $H_1: \theta \ne \theta_0$.

(c) Para $n = 5$, $\theta_0 = 2.0$ y $\alpha = 0.05$, determine el umbral crítico $k^*$ y calcule la potencia de la prueba y el tamaño del Error Tipo II cuando $\theta_1 = 5.0$ (use $\chi^2_{10; 0.95} = 18.3070$ y $\mathbb{P}(\chi^2_{(10)} \le 7.3228) = 0.3054$).

### Pregunta 5 (16 puntos)

Se evalúan dos protocolos de rehabilitación física (A y B) en dos muestras independientes de pacientes: $n_A = 20$ pacientes bajo el protocolo A y $n_B = 30$ pacientes bajo el protocolo B. El tiempo de recuperación (en semanas) arrojó los siguientes resultados:
- **Grupo A:** $n_A = 20$, $\bar{x}_A = 8.40$, $s_A = 0.50$.
- **Grupo B:** $n_B = 30$, $\bar{x}_B = 7.20$, $s_B = 0.60$.

(Use los cuantiles $t_{48; 0.975} = 2.0106$, $t_{48; 0.995} = 2.6822$, $f_{19,29; 0.975} = 2.2313$ y $f_{29,19; 0.975} = 2.4019$).

(a) Suponiendo poblaciones normales con varianzas iguales, construya un intervalo de confianza del $95\%$ para $\mu_A - \mu_B$.

(b) ¿Cambia la conclusión sobre si existe diferencia entre los protocolos si utilizamos un nivel de confianza del $99\%$? Calcule dicho intervalo.

(c) Construya un intervalo de confianza del $95\%$ para el cociente de varianzas $\sigma_A^2/\sigma_B^2$ y evalúe la validez del supuesto de homocedasticidad.

(d) Si queremos estimar simultáneamente la media del grupo A ($\mu_A$) y la varianza del grupo A ($\sigma_A^2$) mediante una región de confianza rectangular $R = I_1 \times I_2$ con nivel de confianza conjunta de al menos $95\%$, ¿con qué nivel de confianza individual debe construirse cada intervalo $I_1$ e $I_2$ según la desigualdad de Bonferroni?
