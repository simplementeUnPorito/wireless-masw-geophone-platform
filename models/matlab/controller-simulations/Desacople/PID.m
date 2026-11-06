model_dir = fileparts(mfilename('fullpath'));
project_root = fileparts(fileparts(fileparts(fileparts(fileparts(model_dir)))));
addpath(fullfile(project_root, 'scripts', 'shared'));
S = load(fullfile(dir_salida('calculos_modelados', 'matlab', ...
    'Simulaciones Controladores', 'Desacople'), 'DesacopleLin.mat'), ...
    "LinearAnalysisToolProject");
model = S.LinearAnalysisToolProject.Results(1).Data.Value;
