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
        if (pageCount < 1 || text is null) return null;
        if (string.IsNullOrWhiteSpace(text)) return new PageSelection([(1, pageCount)]);
        var ranges = new List<(int First, int Last)>();
        foreach (var part in text.Split(','))
        {
            var ends = part.Split('-');
            if (ends.Length > 2 || !int.TryParse(ends[0].Trim(), out var from) || !int.TryParse(ends[^1].Trim(), out var to)
                || from < 1 || to < from || to > pageCount) return null;
            ranges.Add((from, to));
        }
        ranges.Sort((a, b) => a.First.CompareTo(b.First));
        var merged = new List<(int First, int Last)>();
        foreach (var range in ranges)
        {
            if (merged.Count == 0 || range.First > (long)merged[^1].Last + 1)
                merged.Add(range);
            else
                merged[^1] = (merged[^1].First, Math.Max(merged[^1].Last, range.Last));
        }
        return new PageSelection(merged);
    }

    // Store disjoint intervals, not a separate allocation for every page.
    // Indexing and Count stay compatible with IReadOnlyList<int>, including
    // documents whose last valid page is Int32.MaxValue.
    private sealed class PageSelection : IReadOnlyList<int>
    {
        private readonly (int First, int Last)[] ranges;
        private readonly int[] ends;

        internal PageSelection(IEnumerable<(int First, int Last)> ranges)
        {
            this.ranges = ranges.ToArray();
            ends = new int[this.ranges.Length];
            int total = 0;
            for (int i = 0; i < this.ranges.Length; i++)
            {
                total = checked(total + (this.ranges[i].Last - this.ranges[i].First + 1));
                ends[i] = total;
            }
        }

        public int Count => ends.Length == 0 ? 0 : ends[^1];

        public int this[int index]
        {
            get
            {
                if ((uint)index >= (uint)Count) throw new ArgumentOutOfRangeException(nameof(index));
                int i = Array.BinarySearch(ends, index + 1);
                if (i < 0) i = ~i;
                int previous = i == 0 ? 0 : ends[i - 1];
                return ranges[i].First + (index - previous);
            }
        }

        public IEnumerator<int> GetEnumerator()
        {
            foreach (var (first, last) in ranges)
                for (long page = first; page <= last; page++)
                    yield return (int)page;
        }

        System.Collections.IEnumerator System.Collections.IEnumerable.GetEnumerator() => GetEnumerator();
    }

    /// <summary>Checks the request against the queues as they are now (call <see cref="IPrintQueueSource.Refresh"/> right before).</summary>
    public static PrintProblem Validate(PrintRequest request, IReadOnlyList<PrintQueueInfo> queues, int pageCount)
    {
        ArgumentNullException.ThrowIfNull(request);
        ArgumentNullException.ThrowIfNull(queues);
        if (queues.Count == 0) return PrintProblem.NoPrinters;
        var queue = queues.FirstOrDefault(q => q.Name == request.Queue);
        if (queue is null) return PrintProblem.QueueRemoved;
        if (request.Copies < 1 || request.Copies > Math.Min(short.MaxValue, Math.Max(1, queue.MaxCopies))) return PrintProblem.BadCopies;
        if (request.Paper is not null && !queue.Papers.Contains(request.Paper)) return PrintProblem.UnknownPaper;
        if (!ValidMargins(request)) return PrintProblem.BadMargins;
        return ParsePages(request.Pages, pageCount) is null ? PrintProblem.BadPageRange : PrintProblem.None;
    }

    private static bool ValidMargins(PrintRequest request) =>
        request.MarginLeft >= 0 && request.MarginTop >= 0 && request.MarginRight >= 0 && request.MarginBottom >= 0 &&
        (long)request.MarginLeft + request.MarginRight <= 700 && (long)request.MarginTop + request.MarginBottom <= 900;

    /// <summary>Puts a validated request on the app's own document. Rechecks the selected
    /// queue and paper before changing the document. Throws if the selection is no longer
    /// available; never silently substitutes a printer, paper or copy count. The app then
    /// previews it, or prints after the user says so.</summary>
    public static void Apply(PrintRequest request, PrintDocument document)
    {
        ArgumentNullException.ThrowIfNull(request);
        ArgumentNullException.ThrowIfNull(document);
        if (string.IsNullOrWhiteSpace(request.Queue)) throw new ArgumentException("A printer queue must be selected.", nameof(request));
        if (request.Copies < 1 || request.Copies > short.MaxValue) throw new ArgumentOutOfRangeException(nameof(request), "Invalid copy count.");
        if (!ValidMargins(request)) throw new ArgumentOutOfRangeException(nameof(request), "Invalid margins.");

        // Resolve current driver capabilities without modifying the caller's document.
        // Queue removal and driver changes can occur after the UI's Validate call.
        var selected = new PrinterSettings { PrinterName = request.Queue };
        if (!selected.IsValid) throw new InvalidPrinterException(selected);
        if (request.Copies > Math.Max(1, selected.MaximumCopies))
            throw new ArgumentOutOfRangeException(nameof(request), "Copies exceed the printer's current limit.");
        PaperSize? paper = null;
        if (request.Paper is not null)
        {
            foreach (PaperSize size in selected.PaperSizes)
                if (size.PaperName == request.Paper) { paper = size; break; }
            if (paper is null) throw new ArgumentException("The selected paper is no longer available.", nameof(request));
        }

        // Retain unrelated application-owned printer and page settings.
        document.PrinterSettings.PrinterName = request.Queue;
        document.PrinterSettings.Copies = (short)request.Copies;
        document.DefaultPageSettings.Landscape = request.Landscape;
        document.DefaultPageSettings.Margins = new Margins(request.MarginLeft, request.MarginRight, request.MarginTop, request.MarginBottom);
        if (paper is not null) document.DefaultPageSettings.PaperSize = paper;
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
