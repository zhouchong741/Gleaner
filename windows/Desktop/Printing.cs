using System.IO;
using System.Text;
using System.Text.Json;
using System.Windows;
using System.Windows.Controls;
using Microsoft.Web.WebView2.Core;
using Microsoft.Web.WebView2.Wpf;

namespace Gleaner;

partial class Desktop
{
    // Render the same self-contained SVG sheets as macOS. Stream from memory rather
    // than NavigateToString (2 MB limit) or a temporary file with student content.
    async Task Print(bool pdf)
    {
        if (outputBusy) { await Run("shitiFinishPrint(false)"); return; }
        outputBusy=true;
        bool saved=false;
        string? tmp=null;
        using var view=new WebView2 {Width=980,Height=1386,IsHitTestVisible=false,Focusable=false};
        try
        {
            using var payload=JsonDocument.Parse(await Core.ExecuteScriptAsync("shitiPrintPayload()"));
            int count=payload.RootElement.GetProperty("count").GetInt32();
            string html=payload.RootElement.GetProperty("html").GetString()!;
            if (count<1 || !html.StartsWith("<!doctype html>",StringComparison.Ordinal)) throw new IOException();
            const string style="""
                @page{size:A4;margin:0}
                @media print {
                  html,body{width:210mm;height:auto;print-color-adjust:exact}
                  .sheet-page,.sheet-paper{width:210mm;height:296.9mm;display:block}
                  .sheet-page{break-after:page;break-inside:avoid}
                  .sheet-page:last-child{break-after:auto}
                }
                """;
            html=html.Replace("</style>",style+"</style>",StringComparison.Ordinal);
            views.Children.Insert(0,view);
            await view.EnsureCoreWebView2Async(Core.Environment);
            var renderer=view.CoreWebView2;
            renderer.Settings.IsScriptEnabled=false;
            renderer.Settings.IsWebMessageEnabled=false;
            renderer.Settings.AreHostObjectsAllowed=false;
            renderer.Settings.AreDevToolsEnabled=false;
            const string uri="https://print.gleaner.invalid/";
            renderer.AddWebResourceRequestedFilter("*",CoreWebView2WebResourceContext.All,CoreWebView2WebResourceRequestSourceKinds.All);
            renderer.WebResourceRequested+=(_,e)=>{
                e.Response=e.Request.Uri==uri
                    ? Core.Environment.CreateWebResourceResponse(new MemoryStream(Encoding.UTF8.GetBytes(html)),200,"OK",
                        "Content-Type: text/html; charset=utf-8\r\nCache-Control: no-store")
                    : Core.Environment.CreateWebResourceResponse(null,403,"Forbidden","");
            };
            var loaded=new TaskCompletionSource<bool>(TaskCreationOptions.RunContinuationsAsynchronously);
            renderer.NavigationCompleted+=(_,e)=>loaded.TrySetResult(e.IsSuccess);
            renderer.Navigate(uri);
            if (!await loaded.Task.WaitAsync(TimeSpan.FromSeconds(40))) throw new IOException();
            var settings=Core.Environment.CreatePrintSettings();
            settings.ShouldPrintBackgrounds=true;
            settings.ShouldPrintHeaderAndFooter=false;
            settings.MarginLeft=settings.MarginTop=settings.MarginBottom=settings.MarginRight=0;
            settings.MediaSize=CoreWebView2PrintMediaSize.Custom;
            settings.PageWidth=210/25.4;
            settings.PageHeight=297/25.4;
            if (pdf)
            {
                if (SaveDestination("错题练习") is not string dest) return;
                tmp=dest+"."+Guid.NewGuid().ToString("N")+".pdf";
                if (!await renderer.PrintToPdfAsync(tmp,settings)) throw new IOException();
                await Worker("documents.py",["verify",tmp,count.ToString()]);
                File.Move(tmp,dest,true);
                saved=true;
            }
            else
            {
                var dialog=new PrintDialog { UserPageRangeEnabled=true,MinPage=1,MaxPage=(uint)count,PageRange=new PageRange(1,count) };
                if (dialog.ShowDialog()!=true) return;
                settings.PrinterName=dialog.PrintQueue.FullName;
                settings.Copies=dialog.PrintTicket.CopyCount ?? 1;
                if (dialog.PageRangeSelection==PageRangeSelection.UserPages)
                    settings.PageRanges=$"{dialog.PageRange.PageFrom}-{dialog.PageRange.PageTo}";
                if (await renderer.PrintAsync(settings)!=CoreWebView2PrintStatus.Succeeded)
                    throw new IOException();
            }
        }
        catch { MessageBox.Show(this,"无法输出完整练习卷，请检查打印机、保存位置或分页。","拾题"); }
        finally
        {
            views.Children.Remove(view);
            outputBusy=false;
            await Run($"shitiFinishPrint({Json(saved)})");
            if (tmp!=null) File.Delete(tmp);
        }
    }
}
