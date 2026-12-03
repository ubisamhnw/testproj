/**
 * 서버가 `GET /llm/providers` 로 알려 준 provider 의 요구(`api_key`, `base_url`)로 입력칸을 정한다.
 * provider 의 id 나 이름으로 분기하지 않는다. 그래서 서버에 provider 가 추가되어도 화면 코드는 바뀌지 않는다.
 */
export function describeProvider(provider) {
  if (!provider) {
    return {
      showKey: false,
      keyRequired: false,
      showBaseUrl: false,
      baseUrlRequired: false,
      baseUrlHint: null,
    }
  }

  const baseUrlRequired = provider.base_url === 'required'

  return {
    showKey: provider.api_key === 'optional' || provider.api_key === 'required',
    keyRequired: provider.api_key === 'required',
    // `fixed`(서버가 주소를 정함)와 `none` 은 사용자가 주소를 입력하지 않는다.
    showBaseUrl: baseUrlRequired,
    baseUrlRequired,
    baseUrlHint: baseUrlRequired ? (provider.base_url_hint ?? null) : null,
  }
}
