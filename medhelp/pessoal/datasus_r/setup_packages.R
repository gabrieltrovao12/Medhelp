# Script de Instalação de Pacotes R para Análise do DATASUS

# Configura biblioteca local do usuário (sem necessidade de sudo)
local_lib <- Sys.getenv("R_LIBS_USER")
if (!nzchar(local_lib)) {
  local_lib <- file.path(path.expand("~"), "R", "packages")
}
dir.create(local_lib, recursive = TRUE, showWarnings = FALSE)
.libPaths(c(local_lib, .libPaths()))

options(repos = c(CRAN = "https://cloud.r-project.org"))

message("\n=== 1. Instalando Pacotes Base e Utilitários ===")
pacotes_cran <- c("tidyverse", "remotes", "languageserver", "gtsummary", "sf", "geobr")

for (pacote in pacotes_cran) {
  if (!requireNamespace(pacote, quietly = TRUE)) {
    message(paste("Instalando:", pacote))
    install.packages(pacote, lib = local_lib)
  } else {
    message(paste("Já instalado:", pacote))
  }
}

message("\n=== 2. Instalando microdatasus (via GitHub) ===")
if (!requireNamespace("microdatasus", quietly = TRUE)) {
  message("Instalando rfsaldanha/microdatasus...")
  remotes::install_github("rfsaldanha/microdatasus", lib = local_lib)
} else {
  message("microdatasus já instalado.")
}

message("\n=== Instalação concluída com sucesso! ===")
