"""실행 파일(.exe) 진입점.

- 인자 없이 실행(더블클릭): 대화형 모드
- 인자와 함께 실행: 명령행 모드 (python -m sangwon 과 동일)
"""
import sys

if __name__ == "__main__":
    if len(sys.argv) > 1:
        from sangwon.cli import main

        sys.exit(main())
    from sangwon.cli import use_utf8_output
    from sangwon.interactive import main, pause_and_exit

    use_utf8_output()
    try:
        code = main()
    except KeyboardInterrupt:
        code = 1
    pause_and_exit(code)
