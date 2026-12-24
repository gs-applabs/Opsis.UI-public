using System.Drawing.Printing;

namespace Opsis.UI;

/// <summary>One installed printer queue, as the operating system names it.</summary>
public sealed record PrintQueueInfo(string Name, bool IsDefault, IReadOnlyList<string> Papers, int MaxCopies);

/// <summary>Where queues come from; apps use <see cref="SystemPrintQueues"/>, tests give their own.</summary>
public interface IPrintQueueSource
{
    IReadOnlyList<PrintQueueInfo> Refresh();
}

/// <summary>What the user asked for. Margins are hundredths of an inch; an empty page range means everything.</summary>
public sealed record PrintRequest(string Queue)
{
    public int Copies { get; init; } = 1;
    public bool Landscape { get; init; }
    public string? Paper { get; init; }
    public int MarginLeft { get; init; } = 100;
    public int MarginTop { get; init; } = 100;
    public int MarginRight { get; init; } = 100;
    public int MarginBottom { get; init; } = 100;
    public string Pages { get; init; } = "";
}

public enum PrintProblem { None, NoPrinters, QueueRemoved, BadCopies, UnknownPaper, BadMargins, BadPageRange }

/// <summary>
/// The shared printing contract of the library apps (R5 LIB-PRINT-01): queue discovery, exact queue identity, settings and page ranges.
/// The apps keep their own pagination and rendering. Nothing here prints, and no operating-system default is changed.
/// </summary>
public static class SharedPrinting
{
    /// <summary>"1-3, 5" to sorted page numbers within 1..<paramref name="pageCount"/>; empty text is every page; null is not a valid range.</summary>
    public static IReadOnlyList<int>? ParsePages(string? text, int pageCount)
    {
        if (pageCount < 1) return null;
        if (string.IsNullOrWhiteSpace(text)) return Enumerable.Range(1, pageCount).ToArray();
        var pages = new SortedSet<int>();
        foreach (var part in text.Split(','))
        {
            var ends = part.Split('-');
            if (ends.Length > 2 || !int.TryParse(ends[0].Trim(), out var from) || !int.TryParse(ends[^1].Trim(), out var to)
                || from < 1 || to < from || to > pageCount) return null;
            for (var p = from; p <= to; p++) pages.Add(p);
        }
        return pages.ToArray();
    }

    /// <summary>Checks the request against the queues as they are now (call <see cref="IPrintQueueSource.Refresh"/> right before).</summary>
    public static PrintProblem Validate(PrintRequest request, IReadOnlyList<PrintQueueInfo> queues, int pageCount)
    {
        ArgumentNullException.ThrowIfNull(request);
        ArgumentNullException.ThrowIfNull(queues);
        if (queues.Count == 0) return PrintProblem.NoPrinters;
        var queue = queues.FirstOrDefault(q => q.Name == request.Queue);
        if (queue is null) return PrintProblem.QueueRemoved;
        if (request.Copies < 1 || request.Copies > Math.Max(1, queue.MaxCopies)) return PrintProblem.BadCopies;
        if (request.Paper is not null && !queue.Papers.Contains(request.Paper)) return PrintProblem.UnknownPaper;
        if (request.MarginLeft < 0 || request.MarginTop < 0 || request.MarginRight < 0 || request.MarginBottom < 0
            || request.MarginLeft + request.MarginRight > 700 || request.MarginTop + request.MarginBottom > 900) return PrintProblem.BadMargins;
        return ParsePages(request.Pages, pageCount) is null ? PrintProblem.BadPageRange : PrintProblem.None;
    }

    /// <summary>Puts a validated request on the app's own document. The app then previews it, or prints after the user says so.</summary>
    public static void Apply(PrintRequest request, PrintDocument document)
    {
        ArgumentNullException.ThrowIfNull(request);
        ArgumentNullException.ThrowIfNull(document);
        document.PrinterSettings.PrinterName = request.Queue;
        document.PrinterSettings.Copies = (short)Math.Clamp(request.Copies, 1, short.MaxValue);
        document.DefaultPageSettings.Landscape = request.Landscape;
        document.DefaultPageSettings.Margins = new Margins(request.MarginLeft, request.MarginRight, request.MarginTop, request.MarginBottom);
        if (request.Paper is null) return;
        foreach (PaperSize size in document.PrinterSettings.PaperSizes)
            if (size.PaperName == request.Paper) { document.DefaultPageSettings.PaperSize = size; break; }
    }
}

/// <summary>The queues Windows has installed: local, network and virtual.</summary>
public sealed class SystemPrintQueues : IPrintQueueSource
{
    public IReadOnlyList<PrintQueueInfo> Refresh()
    {
        var queues = new List<PrintQueueInfo>();
        try
        {
            var standard = new PrinterSettings().PrinterName;
            foreach (string name in PrinterSettings.InstalledPrinters)
            {
                var settings = new PrinterSettings { PrinterName = name };
                var papers = new List<string>();
                var copies = 1;
                try
                {
                    foreach (PaperSize size in settings.PaperSizes) papers.Add(size.PaperName);
                    copies = Math.Max(1, settings.MaximumCopies);
                }
                catch (Exception ex) when (ex is InvalidPrinterException or System.ComponentModel.Win32Exception) { /* offline queue: listed without details */ }
                queues.Add(new PrintQueueInfo(name, name == standard, papers, copies));
            }
        }
        // no print spooler: the same as no printers
        catch (System.ComponentModel.Win32Exception) { }
        return queues;
    }
}
