if (-not $env:WEZTERM_PANE -or $global:DeskDashOriginalPrompt) {
    return
}

$global:DeskDashOriginalPrompt = $function:prompt
function global:prompt {
    if ($PWD.Provider.Name -eq 'FileSystem') {
        $uri = [Uri]::new($PWD.ProviderPath)
        [Console]::Write("`e]7;$($uri.AbsoluteUri)`e\")
    }
    & $global:DeskDashOriginalPrompt
}
