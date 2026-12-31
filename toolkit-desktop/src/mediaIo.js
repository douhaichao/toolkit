// Native WebView File objects support image editing, drag and clipboard input.
export function pickFiles(accept = '') {
  return new Promise(resolve => {
    const input = document.createElement('input')
    input.type = 'file'; input.multiple = true; input.accept = accept
    input.onchange = () => resolve([...(input.files || [])])
    input.oncancel = () => resolve([])
    input.click()
  })
}
