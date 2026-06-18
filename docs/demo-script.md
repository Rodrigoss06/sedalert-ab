# SedAlert-AB · Script de Demo — Aquathón 2026

Secuencia de pestañas para el pitch de 3 minutos ante el jurado.

---

## Orden recomendado de navegación

### 1. 📊 Operativo (0:00–0:30)
**Narrativa**: "El sistema monitorea la bocatoma en tiempo real."

- Mostrar la barra de estado global (VERDE / AMARILLO / ROJO) en el header
- Señalar la curva de turbidez con los dos picos históricos ROJO
- Destacar los 3 sensores activos y sus lecturas actuales
- Mencionar: "103 856 lecturas cargadas, 5 alertas registradas en 6 meses de histórico"

**Captura recomendada**: barra de estado + gráfico de turbidez con umbrales RN-01/02

---

### 2. 🗺️ Mapa (0:30–0:50)
**Narrativa**: "Identificamos dónde está la erosión más grave."

- Centrar el mapa en la cuenca alta del Chili
- Señalar las subcuencas en color rojo/naranja (riesgo alto RUSLE)
- Superponer capa de sensores IoT sobre el mapa

**Captura recomendada**: mapa con capa RUSLE + puntos de sensores

---

### 3. 🔮 Pronóstico (0:50–1:15)
**Narrativa**: "El Modelo A predice la carga de sedimentos a 3, 7 y 15 días."

- Seleccionar subcuenca 3 (Imata Oeste — zona crítica del demo)
- Horizonte: 7 días
- Mostrar banda de incertidumbre p10–p90
- Señalar el sello RN-19 bajo la tabla de valores
- Mencionar KPIs VEAS y T_arr

**Captura recomendada**: gráfico de forecast + tabla con sello ⚠ RN-19

---

### 4. 🧭 Recomendaciones (1:15–2:00)
**Narrativa**: "El motor de recomendación nos dice qué hacer."

- Seleccionar subcuenca 3
- Ejecutar "Clasificar zona" → muestra CRÍTICA
- Generar Ficha de Decisión
- Recorrer las 3 capas: diagnóstico → alternativas → recomendación
- Expandir tabla de alternativas priorizadas (RET-001, PREV-001, …)
- Desplazar a "Horizontes del Plan": tres columnas Inmediato / Ventana Seca / Cuenca
- Señalar el sello ⚠ RN-19 en cada alternativa

**Captura recomendada**: tabla de alternativas + horizontes del plan + sello RN-19

---

### 5. 📈 Estratégico (2:00–2:40)
**Narrativa**: "El impacto económico y social en números."

- Recorrer los 3 grupos de KPIs: Financiero / Continuidad / Social
- Destacar: SROI proyectado, Costo Evitado (USD), Población beneficiada
- Señalar diferencia MEDIDO vs PROYECTADO
- Mencionar: cifras validadas §0 Documento Técnico v4 (USD 200–300M en riesgo)

**Captura recomendada**: grid de 9 KPIs con badges MEDIDO/PROYECTADO

---

### 6. 📅 Calendario ENSO (2:40–3:00)
**Narrativa**: "El momento óptimo para actuar es 2027–2028."

- Señalar La Niña proyectada 2027–2028 en el timeline
- Mostrar el estado actual del ciclo ENSO y la próxima ventana seca
- Cerrar: "SedAlert-AB nos da la alerta temprana Y el plan de acción."

**Captura recomendada**: timeline ENSO 2015–2030 con ventana estratégica resaltada

---

## Pestañas de apoyo (mostrar si hay preguntas del jurado)

| Pestaña | Cuándo mostrarla |
|---------|-----------------|
| 🌊 SWAT+ | "¿Cómo modelan el transporte de sedimentos?" |
| 🚨 Simular Escenario | "¿Pueden demostrar que el sistema reacciona a eventos?" |
| 💬 Consulta | "¿Puede un técnico de AUTODEMA usar esto sin capacitación?" |
| 🔔 Alertas | "¿Cómo llega la alerta al operador?" |

---

## Screenshots pendientes (capturar manualmente)

Guardar en `docs/screenshots/` con los siguientes nombres:

```
01-operativo-status-bar.png
02-mapa-rusle.png
03-pronostico-forecast.png
04-recomendaciones-ficha.png
05-estrategico-kpis.png
06-calendario-enso.png
```

Pasos para capturar:
1. Abrir http://localhost:8501
2. Navegar a cada pestaña en el orden de arriba
3. Screenshot con `Shift+PrtSc` (área de selección) o herramienta de captura del SO
4. Guardar con el nombre correspondiente en `docs/screenshots/`

---

## Datos demo pre-cargados

| Dataset | Cantidad |
|---------|----------|
| Lecturas de sensores (6 meses) | 103 856 |
| Alertas ROJO/AMARILLO | 5 |
| Fichas de Decisión generadas | 6 |
| Intervenciones ejecutadas | 1 (RET-001, Imata Oeste) |
| Soluciones en catálogo (RF-21) | 12 |

Comandos para resetear al estado inicial del pitch:

```bash
./scripts/seed-demo.sh --reset
./scripts/seed-catalog.sh
./scripts/seed-demo.sh
```
