# bash completion for the aegis command
# Install to /usr/share/bash-completion/completions/aegis

_aegis() {
    local cur prev opts
    COMPREPLY=()
    cur="${COMP_WORDS[COMP_CWORD]}"
    prev="${COMP_WORDS[COMP_CWORD - 1]}"

    opts="--model --analyze-log --review-code --refactor --cve --live --pcap
          --deps --sast --export --formats --index --monitor --interval
          --serve --host --port --no-memory --verbose --version
          --json --sarif --output --fail-on
          --list-models --show-config -h --help"

    case "${prev}" in
        --model)
            COMPREPLY=( $(compgen -W "llama3 codellama qwen2.5-coder qwen3 llava" -- "${cur}") )
            return 0
            ;;
        --formats)
            COMPREPLY=( $(compgen -W "md html pdf" -- "${cur}") )
            return 0
            ;;
        --host)
            COMPREPLY=( $(compgen -W "127.0.0.1 0.0.0.0 localhost" -- "${cur}") )
            return 0
            ;;
        --fail-on)
            COMPREPLY=( $(compgen -W "critical high medium low info" -- "${cur}") )
            return 0
            ;;
        --analyze-log|--review-code|--refactor|--pcap|--export|--monitor|--output)
            COMPREPLY=( $(compgen -f -- "${cur}") )
            return 0
            ;;
        --deps|--sast|--index)
            COMPREPLY=( $(compgen -d -- "${cur}") )
            return 0
            ;;
        --cve)
            COMPREPLY=( $(compgen -W "CVE-2021-44228 CVE-2021-41773 CVE-2021-26084 CVE-2023-44487" -- "${cur}") )
            return 0
            ;;
    esac

    COMPREPLY=( $(compgen -W "${opts}" -- "${cur}") )
    return 0
}

complete -F _aegis aegis
