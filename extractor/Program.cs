// Use OpenKH's public asset reader on the player's own PC install.
using OpenKh.Egs;

if (args.Length != 3)
    throw new ArgumentException("Expected the game image folder, output folder and list of required files.");
var root = Path.GetFullPath(args[1]) + Path.DirectorySeparatorChar;
var needed = new HashSet<string>(File.ReadAllLines(args[2]), StringComparer.OrdinalIgnoreCase);

void Save(string relative, byte[] data)
{
    var target = Path.GetFullPath(Path.Combine(root, relative));
    if (!target.StartsWith(root, StringComparison.OrdinalIgnoreCase))
        throw new IOException("Unexpected asset location.");
    Directory.CreateDirectory(Path.GetDirectoryName(target));
    File.WriteAllBytes(target, data);
}

foreach (var path in Directory.GetFiles(args[0], "kh1_*.hed").Order())
{
    using var index = File.OpenRead(path);
    using var package = File.OpenRead(Path.ChangeExtension(path, "pkg"));
    foreach (var entry in Hed.Read(index))
    {
        if (!EgsTools.Names.TryGetValue(Helpers.ToString(entry.MD5), out var file) || !needed.Remove(file))
            continue;
        package.Position = entry.Offset;
        var asset = new EgsHdAsset(package);
        Save(file, asset.OriginalData);
        foreach (var name in asset.Assets)
            Save(Path.Combine("remastered", file, name), asset.RemasteredAssetsDecompressedData[name]);
    }
}
if (needed.Count != 0)
    throw new IOException($"Missing KH1 assets. Check the English game install. First missing file is {needed.First()}.");
