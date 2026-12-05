# OpenVideoHarness installer for Windows PowerShell 5.1 and PowerShell 7+.
[CmdletBinding(PositionalBinding = $false)]
param(
    [ValidateNotNullOrEmpty()]
    [string]$Dir = $(if ($env:OVH_DIR) { $env:OVH_DIR } else { Join-Path $HOME 'OpenVideoHarness' }),
    [switch]$Refs,
    [switch]$NoSkill,
    [ValidateSet('claude', 'codex', 'all', 'none')]
    [string]$Skill = 'all',
    [ValidateSet('cn', 'off')]
    [string]$Mirror,
    [switch]$Obscura,
    [switch]$Studio,
    [switch]$DryRun,
    [Alias('h')]
    [switch]$Help
)

# Keep functions and preferences local when the one-line installer is piped into a terminal.
& {
    $ErrorActionPreference = 'Stop'
    $PSNativeCommandUseErrorActionPreference = $false

    if ($Help) {
        Write-Host @'
OpenVideoHarness Windows installer

  .\install.ps1 [-Dir PATH] [-Refs] [-NoSkill] [-Skill claude|codex|all|none]
                [-Mirror cn|off] [-Obscura] [-Studio] [-DryRun] [-Help]

  -Dir      Install or update there (default: OVH_DIR or ~\OpenVideoHarness).
  -Refs     Fetch the read-only reference repositories.
  -NoSkill  Skip skill registration. Otherwise use -Skill (default: all).
  -Mirror   Choose mainland China mirrors or turn them off.
            With no saved choice, the installer probes the official sources first.
  -Obscura  Request the optional Obscura browser (no Windows build yet).
  -Studio   Request the Studio preview in a separate folder (not on Windows yet).
  -DryRun   Check prerequisites and print the installation plan without writing or downloading.
'@
        return
    }

    $onWindows = $env:OS -eq 'Windows_NT'
    $obscuraNote = 'Obscura has no Windows build yet: -Obscura skipped.'
    $studioNote = 'The Studio preview does not run on Windows yet: -Studio skipped.'

    function Test-AbsolutePath([string]$Path) {
        if ($env:OS -eq 'Windows_NT') { return $Path -match '^(?:[a-z]:[\\/]|\\\\)' }
        return [IO.Path]::IsPathRooted($Path)
    }

    $separators = @([IO.Path]::DirectorySeparatorChar, [IO.Path]::AltDirectorySeparatorChar)
    $trustedPath = @(foreach ($entry in $env:PATH -split [IO.Path]::PathSeparator) {
        $folder = $entry.Trim().Trim('"')
        if (Test-AbsolutePath $folder) { [IO.Path]::GetFullPath($folder).TrimEnd($separators) }
    })
    function Find-Application([string]$Name) {
        foreach ($command in Get-Command -Name $Name -CommandType Application -All -ErrorAction SilentlyContinue) {
            $folder = [IO.Path]::GetDirectoryName($command.Source)
            if ((Test-AbsolutePath $folder) -and $trustedPath -contains $folder.TrimEnd($separators)) {
                $command.Source
            }
        }
    }

    function Invoke-Native([string]$File, [string[]]$Arguments, [switch]$Capture) {
        # Windows PowerShell can wrap native stderr as an error record when redirected.
        $ErrorActionPreference = 'Continue'
        $outputLines = @()
        # bin\ovh.cmd writes UTF-8: read it as UTF-8 whether captured or shown, or a CP936 console garbles it.
        # With no console attached the setter can throw; the output is then read as it comes.
        $encoding = $null
        try {
            $encoding = [Console]::OutputEncoding
            [Console]::OutputEncoding = [Text.UTF8Encoding]::new($false)
        } catch {
            $encoding = $null
        }
        try {
            if ($Capture) {
                $outputLines = @(& $File @Arguments 2>$null)
            } else {
                & $File @Arguments | Out-Host
            }
            $code = $LASTEXITCODE
        } finally {
            if ($encoding) {
                try { [Console]::OutputEncoding = $encoding } catch { }
            }
        }
        [pscustomobject]@{ Code = $code; Output = $outputLines }
    }

    function Invoke-Required([string]$File, [string[]]$Arguments, [string]$Problem, [switch]$Capture) {
        $result = Invoke-Native $File $Arguments -Capture:$Capture
        if ($result.Code -ne 0) { throw "$Problem (exit $($result.Code))." }
        if ($Capture) { $result.Output }
    }

    function Invoke-Line([string]$File, [string[]]$Arguments, [string]$Problem) {
        $lines = Invoke-Required $File $Arguments $Problem -Capture
        return ($lines -join "`n").Trim()
    }

    function Find-Python {
        $probe = 'import json, sys; print(json.dumps(dict(executable=sys.executable))) if sys.version_info[0] == 3 and sys.version_info[1] >= 9 else sys.exit(1)'
        $names = @()
        if ($env:OVH_PYTHON) { $names += $env:OVH_PYTHON }
        $names += @('python', 'py', 'python3')
        foreach ($name in $names) {
            $applications = if (Test-AbsolutePath $name) {
                if (Test-Path -LiteralPath $name -PathType Leaf) { $name }
            } else { Find-Application $name }
            foreach ($exe in $applications) {
                if ($exe -match '[\\/]WindowsApps[\\/]') { continue }
                $interpreters = @($exe)
                if ($name -eq 'py') {
                    # Listing installed runtimes avoids the install-on-demand behavior of py -3.
                    $listed = Invoke-Native $exe @('-0p') -Capture
                    if ($listed.Code -ne 0) { continue }
                    $interpreters = @(foreach ($line in $listed.Output) {
                        # The default's * comes before the path (newer launchers) or after it (older ones).
                        if ($line -match '^\s*-\S+\s+(?:\*\s+)?(.+?\.exe)(?:\s+\*)?\s*$') { $Matches[1] }
                    })
                }
                foreach ($interpreter in $interpreters) {
                    if ($interpreter -match '[\\/]WindowsApps[\\/]' -or -not (Test-AbsolutePath $interpreter)) { continue }
                    $result = Invoke-Native $interpreter @('-I', '-B', '-S', '-c', $probe) -Capture
                    if ($result.Code -eq 0 -and $result.Output.Count -eq 1) {
                        $path = ($result.Output[0] | ConvertFrom-Json).executable
                        if ($path -and $path -notmatch '[\\/]WindowsApps[\\/]') { return $path }
                    }
                }
            }
        }
    }

    function Update-Checkout([string]$Target) {
        $gitAt = @('-C', $Target)
        $shallow = Invoke-Line $git ($gitAt + @('rev-parse', '--is-shallow-repository')) 'Cannot read the checkout'
        if ($shallow -ne 'true') {
            Invoke-Required $git ($gitAt + @('fetch', '-q')) "Cannot fetch updates for $Target"
            Invoke-Required $git ($gitAt + @('merge', '--ff-only', '--no-overwrite-ignore', '@{u}')) "Cannot fast-forward $Target"
            return
        }

        $upstream = Invoke-Line $git ($gitAt + @('rev-parse', '--symbolic-full-name', '@{u}')) 'Switch to a branch with an upstream before updating'
        $before = Invoke-Line $git ($gitAt + @('rev-parse', '@{u}')) 'Cannot read the previous upstream tip'
        $localCommits = Invoke-Required $git ($gitAt + @('rev-list', "$before..HEAD")) 'Cannot check for local commits' -Capture
        if ($localCommits) { throw "$Target has local commits. Update that branch with Git before rerunning the installer." }
        Invoke-Required $git ($gitAt + @('fetch', '-q', '--depth', '1')) "Cannot fetch the latest commit for $Target"
        $tip = Invoke-Line $git ($gitAt + @('rev-parse', '@{u}')) 'Cannot read the fetched tip'
        $head = Invoke-Line $git ($gitAt + @('rev-parse', 'HEAD')) 'Cannot read HEAD'
        if ($tip -eq $head) { return }
        try {
            $staged = Invoke-Required $git ($gitAt + @('diff', '--cached', '--name-only', 'HEAD', '--')) 'Cannot check staged edits' -Capture
            if ($staged) { throw "$Target has staged changes. Commit or unstage them before updating." }
            # reset --keep protects edited tracked files. Also protect local files at newly tracked paths,
            # including ignored files such as LOCAL.md or files under projects/.
            $added = Invoke-Required $git ($gitAt + @('-c', 'core.quotepath=false', 'diff', '--name-only', '--diff-filter=A',
                '--no-renames', $head, $tip, '--')) 'Cannot check the incoming paths' -Capture
            foreach ($path in $added) {
                if (Test-Path -LiteralPath (Join-Path $Target $path)) {
                    throw "The update would overwrite $path in $Target. Move it before updating."
                }
            }
            Invoke-Required $git ($gitAt + @('reset', '-q', '--keep', $tip)) "Cannot update $Target without overwriting local changes"
        } catch {
            if ($before -ne $tip) {
                # The expected value prevents replacing a tracking ref that another Git process updated.
                $rollback = Invoke-Native $git ($gitAt + @('update-ref', $upstream, $before, $tip))
                if ($rollback.Code -ne 0) { Write-Warning "Could not restore $upstream to its previous value." }
            }
            throw
        }
    }

    function Test-Source([string]$Uri, [switch]$UseNpm) {
        if (-not $UseNpm) {
            try {
                [Net.ServicePointManager]::SecurityProtocol = [Net.ServicePointManager]::SecurityProtocol -bor [Net.SecurityProtocolType]::Tls12
            } catch {}
        }
        for ($attempt = 0; $attempt -lt 2; $attempt++) {
            if ($UseNpm) {
                $result = Invoke-Native $npm @('ping', '--registry', $Uri, '--fetch-timeout=5000', '--fetch-retries=0') -Capture
                if ($result.Code -eq 0) { return $true }
            } else {
                try {
                    Invoke-WebRequest -Uri $Uri -UseBasicParsing -Method Head -TimeoutSec 5 | Out-Null
                    return $true
                } catch {
                    # Any HTTP response, including Forbidden or Not Found, shows that the host answered.
                    if ($_.Exception.Response) { return $true }
                }
            }
        }
        return $false
    }

    function Find-MirrorReason {
        $sources = @(
            @('https://registry.npmjs.org/', 'https://registry.npmmirror.com/'),
            @('https://huggingface.co/', 'https://hf-mirror.com/'),
            @('https://storage.googleapis.com/chrome-for-testing-public/', 'https://cdn.npmmirror.com/binaries/chrome-for-testing/')
        )
        foreach ($pair in $sources) {
            $official = [uri]$pair[0]
            if (-not (Test-Source $pair[0] -UseNpm:($official.Host -eq 'registry.npmjs.org')) -and (Test-Source $pair[1])) {
                "$($official.Host) did not answer twice and $(([uri]$pair[1]).Host) answered"
            }
        }
    }

    function Set-ReferenceNames([string]$Folder, [switch]$Restore) {
        $agentNames = @('.claude', '.agents', 'CLAUDE.md', 'CLAUDE.local.md', 'AGENTS.md', '.mcp.json')
        foreach ($item in Get-ChildItem -LiteralPath $Folder -Force) {
            if ($item.Name -eq '.git') { continue }
            $upstreamName = $item.Name
            if (-not $Restore -and $item.PSIsContainer -and -not ($item.Attributes -band [IO.FileAttributes]::ReparsePoint)) {
                Set-ReferenceNames $item.FullName
            }
            foreach ($name in $agentNames) {
                $neutral = '_upstream_' + $name.TrimStart('.')
                $from, $to = if ($Restore) { $neutral, $name } else { $name, $neutral }
                if ($item.Name -eq $from) {
                    Rename-Item -LiteralPath $item.FullName -NewName $to
                    $upstreamName = $to
                    break
                }
            }
            if ($Restore -and $item.PSIsContainer -and -not ($item.Attributes -band [IO.FileAttributes]::ReparsePoint)) {
                Set-ReferenceNames (Join-Path $Folder $upstreamName) -Restore
            }
        }
    }

    function Install-References([string]$Target) {
        $refsRoot = Join-Path $Target 'references/repos'
        [IO.Directory]::CreateDirectory($refsRoot) | Out-Null
        $list = Join-Path $Target 'references/fetch.sh'
        foreach ($line in Get-Content -LiteralPath $list -Encoding UTF8) {
            # Read the data rows shared with install.sh. The shell script itself is never executed here.
            if ($line -notmatch '^(full|sparse|textonly)\s+([\w.-]+/[\w.-]+)\s+([\w.-]+)(?:\s+(.*))?$') { continue }
            $mode, $repo, $name, $options = $Matches[1], $Matches[2], $Matches[3], $Matches[4]
            $folder = Join-Path $refsRoot $name
            $gitAt = @('-C', $folder)
            try {
                if (Test-Path -LiteralPath (Join-Path $folder '.git')) {
                    Set-ReferenceNames $folder -Restore
                    Invoke-Required $git ($gitAt + @('fetch', '-q')) "Cannot fetch $name"
                    Invoke-Required $git ($gitAt + @('merge', '--ff-only', '--no-overwrite-ignore', '@{u}')) "Cannot fast-forward $name"
                } else {
                    $clone = @('clone', '-q', '--depth', '1')
                    if ($mode -eq 'sparse') { $clone += @('--filter=blob:none', '--sparse') }
                    if ($mode -eq 'textonly') { $clone += @('--filter=blob:none', '--no-checkout') }
                    Invoke-Required $git ($clone + @('--', "https://github.com/$repo.git", $folder)) "Cannot clone $name"
                    if ($mode -eq 'sparse') {
                        $paths = ($options -split '#', 2)[0].Trim() -split '\s+'
                        Invoke-Required $git ($gitAt + @('sparse-checkout', 'set', '--') + $paths) "Cannot set the sparse checkout for $name"
                    } elseif ($mode -eq 'textonly') {
                        $extensions = 'mp4','mov','webm','mkv','gif','mp3','wav','m4a','aac','flac','png','jpg','jpeg','webp',
                                      'psd','ttf','otf','woff','woff2','zip','pdf','onnx','bin'
                        $patterns = @('/*') + @($extensions | ForEach-Object { "!*.$_" })
                        Invoke-Required $git ($gitAt + @('sparse-checkout', 'set', '--no-cone', '--') + $patterns) "Cannot set the text-only checkout for $name"
                        Invoke-Required $git ($gitAt + @('checkout', '-q')) "Cannot check out $name"
                    }
                }
            } catch {
                Write-Warning $_.Exception.Message
            } finally {
                if (Test-Path -LiteralPath (Join-Path $folder '.git')) { Set-ReferenceNames $folder }
            }
        }
    }

    $git = Find-Application 'git' | Select-Object -First 1
    $node = Find-Application 'node' | Select-Object -First 1
    $npm = Find-Application 'npm' | Select-Object -First 1
    $ffmpeg = Find-Application 'ffmpeg' | Select-Object -First 1
    $ffprobe = Find-Application 'ffprobe' | Select-Object -First 1
    $python = Find-Python
    $nodeOk = $false
    if ($node) {
        $version = Invoke-Native $node @('--version') -Capture
        $nodeOk = $version.Code -eq 0 -and $version.Output.Count -eq 1 -and
            $version.Output[0] -match '^v(\d+)\.' -and [int]$Matches[1] -ge 22
    }
    $missing = @(
        if (-not $git) { 'Git: winget install --exact --id Git.Git' }
        if (-not $nodeOk -or -not $npm) { 'Node.js 22+ and npm: winget install --exact --id OpenJS.NodeJS.LTS' }
        if (-not $ffmpeg -or -not $ffprobe) { 'FFmpeg and ffprobe: winget install --exact --id Gyan.FFmpeg' }
        if (-not $python) { 'Python 3.9+: winget install --exact --id Python.Python.3.12' }
    )
    if ($missing.Count) {
        foreach ($hint in $missing) { Write-Warning $hint }
        Write-Host 'Open a new PowerShell window after installing prerequisites so it sees them on PATH.'
    } else {
        Write-Host 'Prerequisites found: Git, Node.js 22+, npm, FFmpeg, ffprobe, Python 3.9+.'
    }

    $provider = $null
    $drive = $null
    $target = $ExecutionContext.SessionState.Path.GetUnresolvedProviderPathFromPSPath($Dir, [ref]$provider, [ref]$drive)
    if ($provider.Name -ne 'FileSystem') { throw '-Dir must be a filesystem path.' }
    $skillTarget = if ($NoSkill) { 'none' } else { $Skill.ToLowerInvariant() }
    if ($DryRun) {
        Write-Host "Dry run for $target"
        Write-Host '  Clone or safely update the checkout.'
        if ($Mirror) { Write-Host "  Use mirror setting $Mirror." }
        else { Write-Host '  Keep the saved mirror setting, or probe the official sources.' }
        Write-Host '  Install ClaudeAnimationBase and HyperFrames with npm.'
        if ($Refs) { Write-Host '  Fetch the read-only reference repositories.' }
        Write-Host '  Create LOCAL.md from LOCAL.example.md if absent.'
        if ($skillTarget -ne 'none') { Write-Host "  Register skills for $skillTarget." }
        if ($Obscura) { if ($onWindows) { Write-Host "  $obscuraNote" } else { Write-Host '  Run ovh web install for Obscura.' } }
        if ($Studio) { if ($onWindows) { Write-Host "  $studioNote" } else { Write-Host '  Run ovh studio --install for the Studio preview.' } }
        Write-Host '  Run ovh doctor --fill-local --first.'
        return
    }
    if ($missing.Count) { throw 'Install the prerequisites above, then rerun this installer.' }

    $repoUrl = if ($env:OVH_REPO) { $env:OVH_REPO } else { 'https://github.com/ZLHad/OpenVideoHarness.git' }
    if (Test-Path -LiteralPath (Join-Path $target '.git')) {
        Write-Host "Updating $target"
        Update-Checkout $target
    } else {
        Write-Host "Cloning into $target (newest commit only)"
        Invoke-Required $git @('clone', '-q', '--depth', '1', '--single-branch', '--', $repoUrl, $target) 'Could not download OpenVideoHarness. Check the network or proxy and rerun the installer'
    }

    $ovh = Join-Path $target 'bin/ovh.cmd'
    $oldPython = $env:OVH_PYTHON
    # The script may run inside the caller's own PowerShell (irm | iex): put back every variable it changes.
    $oldEnv = @{}
    Push-Location -LiteralPath $target
    try {
        $env:OVH_PYTHON = $python
        $mode = $Mirror
        $why = "install.ps1 -Mirror $Mirror"
        if (-not $mode) {
            $saved = Invoke-Line $ovh @('settings', 'mirror', '--get') 'Could not read the mirror setting'
            if ($saved -eq 'auto') {
                $reason = @(Find-MirrorReason) -join '; '
                if ($reason) {
                    Write-Host "$reason. Using the mainland China mirrors."
                    $mode = 'cn'
                    $why = "install.ps1, $reason"
                }
            }
        }
        if ($mode) {
            Invoke-Required $ovh @('settings', 'mirror', $mode.ToLowerInvariant(), '--why', $why, '--no-chrome') 'Could not save the mirror setting'
        }
        $settings = Invoke-Required $ovh @('settings', '--json') 'Could not read mirror exports' -Capture
        $exports = (($settings -join "`n") | ConvertFrom-Json).exports
        foreach ($property in $exports.PSObject.Properties) {
            if (-not $oldEnv.ContainsKey($property.Name)) {
                $oldEnv[$property.Name] = [Environment]::GetEnvironmentVariable($property.Name, 'Process')
            }
            if ($null -eq $property.Value) {
                Remove-Item -LiteralPath "Env:$($property.Name)" -ErrorAction SilentlyContinue
            } else {
                [Environment]::SetEnvironmentVariable($property.Name, $property.Value, 'Process')
            }
        }

        Write-Host 'Installing the bundled engine (ClaudeAnimationBase)'
        Push-Location -LiteralPath (Join-Path $target 'engines/ClaudeAnimationBase')
        try {
            $result = Invoke-Native $npm @('install', '--silent')
            if ($result.Code -ne 0) { Write-Warning 'The hand-drawn engine packages did not install. Rerun this installer to retry.' }
        } finally { Pop-Location }
        if ($Refs) {
            Write-Host 'Fetching read-only reference repositories'
            Install-References $target
        }
        Write-Host 'Installing the renderer for style swatches (HyperFrames)'
        Push-Location -LiteralPath (Join-Path $target 'styles/_swatch')
        try {
            $result = Invoke-Native $npm @('ci', '--silent')
            if ($result.Code -ne 0) { Write-Warning 'HyperFrames did not install. ovh style will retry when needed.' }
        } finally { Pop-Location }
        if ($env:OVH_MIRROR -eq 'cn') {
            $result = Invoke-Native $ovh @('settings', 'chrome')
            if ($result.Code -ne 0) { Write-Warning 'ovh settings chrome can retry the Chrome download.' }
        }

        if (-not (Test-Path -LiteralPath 'LOCAL.md')) {
            Copy-Item -LiteralPath 'LOCAL.example.md' -Destination 'LOCAL.md'
        }
        if ($skillTarget -ne 'none') {
            $result = Invoke-Native $ovh @('install-skill', $skillTarget)
            if ($result.Code -ne 0) { Write-Warning "Skill registration failed. bin\ovh.cmd install-skill $skillTarget can retry it." }
        }
        if ($Obscura -and $onWindows) {
            Write-Warning $obscuraNote
        } elseif ($Obscura) {
            $result = Invoke-Native $ovh @('web', 'install')
            if ($result.Code -ne 0) { Write-Warning 'Obscura could not be installed. bin\ovh.cmd web install can retry it.' }
        }
        $studioCode = 0
        if ($Studio -and $onWindows) {
            Write-Warning $studioNote
        } elseif ($Studio) {
            $result = Invoke-Native $ovh @('studio', '--install')
            $studioCode = $result.Code
            if ($studioCode -ne 0) { Write-Warning 'The Studio preview did not finish. bin\ovh.cmd studio --install can retry it.' }
        }

        $doctor = Invoke-Native $ovh @('doctor', '--fill-local', '--first')
        switch ($doctor.Code) {
            0 { Write-Host "OpenVideoHarness is ready at $target." }
            3 { Write-Host "OpenVideoHarness is installed at $target. One prerequisite could not be checked." }
            default { Write-Host "OpenVideoHarness is installed at $target. The first film needs the prerequisites listed above." }
        }
        Write-Host 'Open Claude Code or Codex in that folder and describe your first film.'
        Write-Host 'For the full machine report, run bin\ovh.cmd doctor.'
        if ($studioCode -ne 0) { exit $studioCode }
    } finally {
        foreach ($name in $oldEnv.Keys) {
            # PowerShell passes $null to a .NET string as '', which newer .NET keeps as an empty variable: remove instead.
            if ($null -eq $oldEnv[$name]) {
                Remove-Item -LiteralPath "Env:$name" -ErrorAction SilentlyContinue
            } else {
                [Environment]::SetEnvironmentVariable($name, $oldEnv[$name], 'Process')
            }
        }
        $env:OVH_PYTHON = $oldPython
        Pop-Location
    }
}
