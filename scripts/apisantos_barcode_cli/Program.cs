using System.Text.Json;
using ApiSantosNS.Santos;

if (args.Length == 0)
{
    Console.Error.WriteLine("Uso: ApiSantosBarcodeCli <codigo_barras>");
    Environment.Exit(1);
    return;
}

var cbarras = (args[0] ?? "").Trim();

if (cbarras.Length == 0)
{
    Console.Error.WriteLine("Codigo de barras vacio.");
    Environment.Exit(1);
    return;
}

try
{
    var referencia = CBarrasPiezasDesglosado.DimeReferencia(cbarras);

    var res = new
    {
        cbarras,
        tipoPieza = Cbarras.DimeTipoPieza(cbarras).ToString(),
        año = CBarrasPiezasDesglosado.DimeAño(cbarras),
        ref1 = CBarrasPiezasDesglosado.DimeSemana(cbarras),
        ref2 = CBarrasPiezasDesglosado.DimeCocina(cbarras),
        linea = CBarrasPiezasDesglosado.DimeLinea(cbarras),
        orden = CBarrasPiezasDesglosado.DimeOrden(cbarras),
        esUrgente = CBarrasPiezasDesglosado.DimeEsUrgente(cbarras),
        refFormato = CBarrasPiezasDesglosado.DimeRefFormato_Ref2Linea(cbarras),
        referencia = new
        {
            referencia.Año,
            referencia.Ref1,
            referencia.Ref2,
            referencia.Linea,
            referencia.EsUrgente
        }
    };

    Console.WriteLine(JsonSerializer.Serialize(res, new JsonSerializerOptions
    {
        WriteIndented = true
    }));
}
catch (Exception ex)
{
    Console.Error.WriteLine(ex.ToString());
    Environment.Exit(2);
}
