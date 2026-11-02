# Spec 003 — Inventory Dashboard (Delta)

## ADDED Requirements

### Requirement: REQ-REPACTA-001 Mapeo de columnas en actas
The system SHALL inject CANT. into column A, U.M. into the merged B:D cells, and DESCRIPCIÓN into column E of every Normal and Extenso acta.

#### Scenario: Data follows the template columns
- **WHEN** an Entrega or Consumo acta is generated in Normal or Extenso format
- **THEN** every line writes CANT. in A, U.M. in merged B:D, and DESCRIPCIÓN in E

### Requirement: REQ-REPACTA-002 Fecha por formato de acta
The system SHALL write the acta date in the format-specific cell: A6 for Normal and A5 for Extenso.

#### Scenario: Each format uses its own date cell
- **WHEN** a Normal or Extenso acta is generated
- **THEN** the date is written in A6 for Normal or A5 for Extenso respectively

### Requirement: REQ-REPACTA-003 Título de Consumo por formato
WHEN the acta type is CONSUMO, the system SHALL replace the title in A2 for Normal or B2 for Extenso; the system SHALL preserve the ENTREGA title.

#### Scenario: Consumo replaces the correct title cell
- **WHEN** a CONSUMO acta is generated
- **THEN** its title is replaced in A2 for Normal or B2 for Extenso

#### Scenario: Entrega keeps its title
- **WHEN** an ENTREGA acta is generated
- **THEN** its template title remains unchanged

### Requirement: REQ-REPACTA-004 Desborde de actas
WHILE lines exceed base capacity (16 for Normal, 20 for Extenso), the system SHALL insert rows copying style, height and the B:D merge, and SHALL displace lower blocks, merges, row heights and anchored images intact.

#### Scenario: Overflow preserves the workbook structure
- **WHEN** a Normal acta exceeds 16 lines or an Extenso acta exceeds 20 lines
- **THEN** rows are inserted with the reference style, height and B:D merge, and all affected lower content is displaced intact

### Requirement: REQ-REPACTA-005 Contrato permanente de plantillas
The system SHALL maintain a permanent automated contract test verifying CANT./U.M./DESCRIPCION headers, date cells and title cells of all four templates, so a future manual template edit fails in CI.

#### Scenario: Four templates satisfy the contract
- **WHEN** the contract test runs for Normal, Extenso, Inventario and Referencia
- **THEN** it verifies the protected headers, date cell and title cell of each template

#### Scenario: Manual template drift fails CI
- **WHEN** a manual edit changes a protected header, date cell or title cell
- **THEN** the contract test fails in CI

### Requirement: REQ-REPINV-016 Rótulo de la subsección Inventario
The Reportes subsection SHALL be labelled exactly «Inventario», not «INVENTARIO».

#### Scenario: Exact subsection label
- **WHEN** the Reportes subsections are rendered
- **THEN** the label is «Inventario» and the uppercase variant «INVENTARIO» is not used

### Requirement: REQ-REPINV-017 Selectores de Inventario y Referencia
WHEN the user opens Reportes › Inventario, the UI SHALL show Unidad and Documento selectors (Inventario | Referencia, default Inventario), without Desde, Hasta or Acta.

#### Scenario: Default document and available filters
- **WHEN** the user opens Reportes › Inventario
- **THEN** Unidad and Documento are visible, Documento defaults to Inventario with Referencia as the other option, and Desde, Hasta and Acta are absent

### Requirement: REQ-REPINV-018 Vista previa del documento elegido
WHILE a Unidad is selected, the UI SHALL show the chosen document's CANTIDAD / U.M. / DESCRIPCIÓN table from the corresponding endpoint's `formato=json`, without client-side calculation or aggregation.

#### Scenario: Table comes from the selected endpoint
- **WHEN** a Unidad and either Inventario or Referencia are selected
- **THEN** the table renders that endpoint's JSON lines in CANTIDAD / U.M. / DESCRIPCIÓN without calculating or aggregating them in the client

### Requirement: REQ-REPINV-019 Exportación del documento elegido
WHEN the user presses the single dynamic button `Exportar XLSX (INV)` or `Exportar XLSX (REF)` for the chosen document, the UI SHALL download that document's XLSX.

#### Scenario: Single button exports the current document
- **WHEN** the user presses `Exportar XLSX (INV)` for Inventario or `Exportar XLSX (REF)` for Referencia
- **THEN** only the chosen document's XLSX is downloaded

### Requirement: REQ-REPINV-020 Exportación no disponible
IF no Unidad is selected, or the chosen document is loading, empty or in error, THEN the button SHALL be disabled with a visible reason associated via `aria-describedby`.

#### Scenario: Every unavailable state has an accessible reason
- **WHEN** there is no Unidad, or the chosen document is loading, empty or in error
- **THEN** the export button is disabled and its visible reason is exposed through `aria-describedby`

### Requirement: REQ-REPINV-021 Referencia vacía
IF the Unidad has no Referencia, THEN the UI SHALL show exactly «La Referencia de la Unidad está vacía; no hay nada que exportar» without offering a download; a direct `formato=xlsx` request SHALL still respond 404.

#### Scenario: Empty Referencia offers no download
- **WHEN** the selected Unidad has no Referencia lines
- **THEN** the UI shows exactly «La Referencia de la Unidad está vacía; no hay nada que exportar» and does not offer a download

#### Scenario: Direct XLSX request remains empty
- **WHEN** `formato=xlsx` is requested directly for a Unidad without Referencia lines
- **THEN** the endpoint responds 404

### Requirement: REQ-REPINV-022 Reinicio del feedback de exportación
WHEN the user changes Unidad or Documento, the UI SHALL reset previous export feedback so a message from another Unidad or document does not persist.

#### Scenario: Selection change clears prior feedback
- **WHEN** export feedback exists and the user changes Unidad or Documento
- **THEN** the previous feedback is cleared and is not presented for the new selection
