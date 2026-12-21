using System.Diagnostics;
using System.IO;
using System.Text.Json;
using System.Text.RegularExpressions;
using System.Windows;
using Microsoft.Win32;

namespace Gleaner;

partial class Desktop
{
    static async Task Worker(string name, string[] args, string? input=null, int timeout=120)
    {
        var info=Backend.Command(Backend.Python,"-I","-B","-X","utf8",Path.Combine(Backend.Root,"windows","workers",name));
        foreach (var arg in args) info.ArgumentList.Add(arg);
        using var child=Process.Start(info)!;
        child.BeginErrorReadLine();
        child.BeginOutputReadLine();
        if (input!=null) await child.StandardInput.WriteLineAsync(input);
        child.StandardInput.Close();
        try { await child.WaitForExitAsync().WaitAsync(TimeSpan.FromSeconds(timeout)); }
        catch(TimeoutException) { if (!child.HasExited) child.Kill(true); throw; }
        if (child.ExitCode!=0) throw new IOException("本机操作失败。");
    }

    void StopWatching()
    {
        var old = watcher;
        watcher=null;
        if (old is { HasExited:false }) old.StandardInput.Close();
    }

    void Watch()
    {
        if (watcher!=null || mock || twain) return;
        var info=Backend.Command(Path.Combine(Backend.Root,"bin","Capture.exe"),"--watch");
        watcher=Process.Start(info)!;
        watcher.BeginErrorReadLine();
        _ = Notifications(watcher);
    }

    async Task Notifications(Process source)
    {
        try
        {
            while (await source.StandardOutput.ReadLineAsync() is string line)
            {
                if (watcher!=source || closing || !ready || line.Length>4096) continue;
                using var doc=JsonDocument.Parse(line);
                var item=doc.RootElement.GetProperty("item").Deserialize<Scanner>();
                bool present=doc.RootElement.GetProperty("present").GetBoolean();
                if (item?.Valid()==true) await Run($"shitiScannerChanged({Json(item)},{Json(present)})");
            }
        }
        catch { /* Manual refresh is available even if the driver stopped listening. */ }
        finally
        {
            if (watcher==source) watcher=null;
            source.Dispose();
        }
    }

    async Task Switch(string action,string? key)
    {
        if (mock) { await Run("toast('模拟模式使用独立资料库，不能切换到真实资料。')"); return; }
        if (outputBusy || backend==null) return;
        bool copy=action=="storageCopy";
        string target;
        if (action=="backupSwitch")
        {
            if (key==null || !Regex.IsMatch(key,@"\A[a-f0-9]{32}\z")) return;
            target=Path.Combine(profile,"Backups","Restored",key);
        }
        else
        {
            var chooser=new OpenFolderDialog {Title=copy?"选择新建 data 的位置":"选择已有拾题资料库"};
            if (chooser.ShowDialog(this)!=true) return;
            target=copy ? Path.Combine(chooser.FolderName,"data") : chooser.FolderName;
        }
        if (MessageBox.Show(this,$"切换到以下资料库？原目录会保留。\n{target}","拾题",MessageBoxButton.OKCancel,
                            MessageBoxImage.Question,MessageBoxResult.Cancel)!=MessageBoxResult.OK) return;
        if (InsideApp(target))
        {
            MessageBox.Show(this,"请选择安装目录以外的位置，避免升级时影响资料。","拾题");
            return;
        }
        if (copy) await Worker("storage.py",["destination",home,target]);
        else await Worker("storage.py",["check",target]);
        closing=true;
        var previous=home;
        try
        {
            if (await Evaluate("await closeForStorageChange()")!="closed")
            {
                MessageBox.Show(this,"请等待当前任务完成并保存后重试。","拾题");
                return;
            }
            StopWatching();
            await backend.WaitForExit();
            backend.Dispose();
            backend=null;
            if (copy) await Worker("storage.py",["copy",previous,target],timeout:1800);
            await Start(target,true);
        }
        catch
        {
            if (backend==null || backend.Exited)
            {
                MessageBox.Show(this,"没有切换资料库，将重新打开原目录。","拾题");
                try { await Start(previous,true); }
                catch { Fail("请确认原资料目录仍然可用。"); }
            }
            else throw;
        }
        finally { closing=false; }
    }

    string? SaveDestination(string title)
    {
        var dialog=new SaveFileDialog { FileName=title+".pdf", DefaultExt=".pdf", Filter="PDF (*.pdf)|*.pdf",AddExtension=true };
        if (dialog.ShowDialog(this)!=true) return null;
        var target=Path.GetFullPath(dialog.FileName);
        var dir=new DirectoryInfo(Path.GetDirectoryName(target)!);
        for (var p=dir;p!=null;p=p.Parent)
            if (p.Attributes.HasFlag(FileAttributes.ReparsePoint) ||
                string.Equals(p.FullName,home,StringComparison.OrdinalIgnoreCase) ||
                string.Equals(p.FullName,Backend.Root,StringComparison.OrdinalIgnoreCase))
                throw new IOException("请选择资料库以外的位置。");
        if (InsideApp(target) || !target.EndsWith(".pdf",StringComparison.OrdinalIgnoreCase)) throw new IOException();
        return target;
    }

    async Task Export(JsonElement ids)
    {
        string? tmp=null;
        string message="";
        if (outputBusy) { await Run("paperExportFinished('正在输出，请稍后再试。')"); return; }
        outputBusy=true;
        try
        {
            if (ids.ValueKind!=JsonValueKind.Array || ids.GetArrayLength()==0) throw new IOException();
            if (SaveDestination("扫描原卷") is not string dest) return;
            tmp=dest+"."+Guid.NewGuid().ToString("N")+".pdf";
            await Worker("documents.py",["export",home,tmp],ids.GetRawText(),300);
            File.Move(tmp,dest,true);
            message=$"已导出整卷 PDF，共 {ids.GetArrayLength()} 页。";
        }
        catch { message="未能导出整卷 PDF，请检查原件和保存位置。"; }
        finally
        {
            outputBusy=false;
            if (tmp!=null) File.Delete(tmp);
            await Run($"paperExportFinished({Json(message)})");
        }
    }

    async Task Smoke()
    {
        // Exercise the packaged runtime, native bridge and a real scan job without physical devices.
        smokeStage=15;
        var result=await Evaluate("""
          await (async()=>{
            const until=async f=>{for(let i=0;i<500;i++){if(f())return;await new Promise(r=>setTimeout(r,100))}throw Error()}
            await until(()=>scannerResult?.ok)
            if(selectedScanner()?.transport!=='usb')return 'selection'
            go('scan')
            await perform('scan',{title:'验收样卷',subject:'数学',size:'A4'})
            if(catalog.length!==1||!catalog[0].ocr)return 'ocr'
            const group=catalog[0].id
            await perform('scan',{group,subject:'数学',size:'A4'})
            if(catalog.length!==2||catalog.some(p=>!p.ocr||p.group!==group)||!catalog.some(p=>p.part===2))return 'append'
            if(catalog.some(p=>!p.recoverAI))return 'sample'
            await perform('recognizeGroup',{group,pages:recognitionScope(catalog)})
            if(catalog.some(p=>!p.questions?.length||p.model!=='离线模拟样题'))return 'review'
            for(const r of ['papers','book','quiz','date','chart','settings','home']){
              go(r)
              if(!document.querySelector('#view').childElementCount)return r
            }
            await flush()
            return 'ok'
          })()
          """,150);
        if (result!="ok")
        {
            smokeStage=result switch { "selection"=>16, "ocr"=>17, "append"=>18, "error"=>19, "sample"=>22, "review"=>23, _=>20 };
            Fail("自检失败。");
            return;
        }
        smokeStage=21;
        await CloseApp(true);
    }
}
