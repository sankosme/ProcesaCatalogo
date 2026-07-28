using System.Reflection;

var ruta = "";

try
{
    var ensamblado = AppDomain.CurrentDomain.GetAssemblies()
        .FirstOrDefault(x => x.GetName().Name != null && x.GetName().Name.Equals("ApiSantosNS", StringComparison.OrdinalIgnoreCase));

    if (ensamblado == null)
    {
        ensamblado = Assembly.Load("ApiSantosNS");
    }

    ruta = ensamblado.Location;

    Console.WriteLine("OK ensamblado cargado");
    Console.WriteLine("Assembly: " + ensamblado.FullName);
    Console.WriteLine("Ruta: " + ruta);
    Console.WriteLine();

    var tipos = ensamblado.GetTypes()
        .OrderBy(x => x.FullName)
        .ToList();

    Console.WriteLine("Total tipos: " + tipos.Count);
    Console.WriteLine();

    var candidatos = tipos
        .Where(x =>
            (x.FullName ?? "").Contains("barra", StringComparison.OrdinalIgnoreCase) ||
            (x.FullName ?? "").Contains("barcode", StringComparison.OrdinalIgnoreCase) ||
            (x.FullName ?? "").Contains("codigo", StringComparison.OrdinalIgnoreCase) ||
            (x.FullName ?? "").Contains("etiqueta", StringComparison.OrdinalIgnoreCase))
        .Select(x => x.FullName)
        .ToList();

    Console.WriteLine("Tipos candidatos:");

    if (candidatos.Count == 0)
    {
        Console.WriteLine("  No encontre tipos con nombres barcode/codigo/barra/etiqueta.");
    }
    else
    {
        foreach (var item in candidatos)
        {
            Console.WriteLine("  " + item);
        }
    }

    Console.WriteLine();
    Console.WriteLine("Primeros 40 tipos:");

    foreach (var item in tipos.Take(40))
    {
        Console.WriteLine("  " + item.FullName);
    }

    Console.WriteLine();
    Console.WriteLine("Metodos publicos de tipos candidatos:");

    foreach (var tipo in tipos.Where(x => candidatos.Contains(x.FullName)).OrderBy(x => x.FullName))
    {
        Console.WriteLine();
        Console.WriteLine(tipo.FullName);

        var metodos = tipo.GetMethods(BindingFlags.Public | BindingFlags.Instance | BindingFlags.Static | BindingFlags.DeclaredOnly)
            .OrderBy(x => x.Name)
            .ToList();

        if (metodos.Count == 0)
        {
            Console.WriteLine("  Sin metodos publicos declarados");
            continue;
        }

        foreach (var metodo in metodos)
        {
            var pars = metodo.GetParameters()
                .Select(x => x.ParameterType.Name + " " + x.Name);

            var flags = metodo.IsStatic ? " static" : "";
            Console.WriteLine("  " + metodo.ReturnType.Name + " " + metodo.Name + "(" + string.Join(", ", pars) + ")" + flags);
        }
    }

    Console.WriteLine();
    Console.WriteLine("Prueba real con codigo de pieza 60710000101:");

    var tipoPieza = tipos.FirstOrDefault(x => x.FullName == "ApiSantosNS.Santos.CBarrasPiezasDesglosado");

    if (tipoPieza != null)
    {
        Console.WriteLine("  Tipo abstracto: " + tipoPieza.IsAbstract);
        Console.WriteLine("  BaseType: " + tipoPieza.BaseType);

        var derivados = tipos.Where(x => x.BaseType == tipoPieza).Select(x => x.FullName).ToList();

        Console.WriteLine("  Tipos derivados:");

        if (derivados.Count == 0)
        {
            Console.WriteLine("    ninguno");
        }
        else
        {
            foreach (var item in derivados)
            {
                Console.WriteLine("    " + item);
            }
        }

        var cb = "60710000101";

        var mAño = tipoPieza.GetMethod("DimeAño");
        var mSemana = tipoPieza.GetMethod("DimeSemana");
        var mCocina = tipoPieza.GetMethod("DimeCocina");
        var mLinea = tipoPieza.GetMethod("DimeLinea");
        var mOrden = tipoPieza.GetMethod("DimeOrden");
        var mUrgente = tipoPieza.GetMethod("DimeEsUrgente");
        var mRef = tipoPieza.GetMethod("DimeReferencia");
        var mRefFormato = tipoPieza.GetMethod("DimeRefFormato_Ref2Linea");

        object obj = null;

        if (mAño != null && !mAño.IsStatic)
        {
            var tipoInstanciable = tipos.FirstOrDefault(x => x.BaseType == tipoPieza && !x.IsAbstract);

            if (tipoInstanciable != null)
            {
                obj = Activator.CreateInstance(tipoInstanciable);
                Console.WriteLine("  Tipo usado para instanciar: " + tipoInstanciable.FullName);
            }
        }

        Console.WriteLine("  Año: " + mAño?.Invoke(obj, new object[] { cb }));
        Console.WriteLine("  Semana: " + mSemana?.Invoke(obj, new object[] { cb }));
        Console.WriteLine("  Cocina: " + mCocina?.Invoke(obj, new object[] { cb }));
        Console.WriteLine("  Linea: " + mLinea?.Invoke(obj, new object[] { cb }));
        Console.WriteLine("  Orden: " + mOrden?.Invoke(obj, new object[] { cb }));
        Console.WriteLine("  EsUrgente: " + mUrgente?.Invoke(obj, new object[] { cb }));
        Console.WriteLine("  RefFormato_Ref2Linea: " + mRefFormato?.Invoke(obj, new object[] { cb }));

        var referencia = mRef?.Invoke(obj, new object[] { cb });

        if (referencia == null)
        {
            Console.WriteLine("  Referencia: null");
        }
        else
        {
            var tipoRef = referencia.GetType();
            Console.WriteLine("  Referencia tipo: " + tipoRef.FullName);

            foreach (var prop in tipoRef.GetProperties(BindingFlags.Public | BindingFlags.Instance).OrderBy(x => x.Name))
            {
                object valor = null;

                try
                {
                    valor = prop.GetValue(referencia);
                }
                catch (Exception ex2)
                {
                    valor = "ERROR " + ex2.Message;
                }

                Console.WriteLine("    " + prop.Name + ": " + (valor ?? "null"));
            }
        }
    }
}
catch (Exception ex)
{
    Console.WriteLine("ERROR");
    Console.WriteLine(ex.ToString());
    Environment.ExitCode = 1;
}
