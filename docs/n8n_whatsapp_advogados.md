# Envio de WhatsApp para advogados cadastrados

A interface agora permite atribuir um lead a um advogado usando a tabela `lead_lawyer`.

Para o n8n enviar para advogados, o fluxo recomendado é:

```text
Buscar leads NEW
→ Buscar vínculos lead_lawyer com status ASSIGNED
→ Buscar advogado pelo lawyer_id
→ Enviar WhatsApp para lawyer.phone_number
→ Atualizar lead_lawyer.status para NOTIFIED
→ Atualizar lead.status para SENT
```

No node de envio do WhatsApp, use o telefone do advogado:

```javascript
{{
JSON.stringify({
  messaging_product: "whatsapp",
  to: $json.phone_number,
  type: "text",
  text: {
    preview_url: false,
    body: $json.mensagem
  }
})
}}
```

O campo `phone_number` deve estar no formato:

```text
5591999999999
```

Sem `+`, espaços, parênteses ou traços.
